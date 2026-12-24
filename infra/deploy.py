#!/usr/bin/env python3
"""Deploy the Azure resources and create the Search knowledge objects."""

import copy
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

API_VERSION = "2026-10-01"
GRAPH_API_VERSION = "2026-11-01-preview"
SOURCE_NAME = "ks-github"
BASE_NAME = "kb-brain"
CONTAINER_NAME = "github-knowledge"
GRAPH_SOURCE_NAME = "ks-graph"
GRAPH_BASE_NAME = "kb-brain-graph"
GRAPH_CONTAINER_NAME = "graph-knowledge"
SEARCH_RESOURCE = "https://search.azure.com"
PUBLISHER_APP_PREFIX = "brain-github-publisher"
PUBLISHER_ROLE = "Storage Blob Data Contributor"
GITHUB_OIDC_ISSUER = "https://token.actions.githubusercontent.com"
GITHUB_OIDC_AUDIENCE = "api://AzureADTokenExchange"
GITHUB_FEDERATION_NAME = "github-owner-main"
GITHUB_MCP_CONNECTION = "brain-github-mcp"
GITHUB_TOOLBOX = "brain-github"
GITHUB_TOOLBOX_CONNECTION_PREFIX = "brain-github-tb-v"
GITHUB_MCP_URL = "https://api.githubcopilot.com/mcp"
GITHUB_MCP_CONNECTOR = "foundrygithubmcp"
GITHUB_MCP_ENTITY = (
    "azureml://location/eastus/apiCenter/registry-prod-bl/"
    "type/tools/objectId/github-mcp-server/version/1"
)


class DeploymentError(Exception):
    pass


def az(*args):
    command = ["az", *args, "--output", "json", "--only-show-errors"]
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.returncode:
        raise DeploymentError(result.stderr.strip() or f"Azure CLI failed: {args[0]}")
    if not result.stdout.strip():
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DeploymentError("Azure CLI did not return valid JSON.") from exc


def azd(*args):
    command = ["azd", *args, "--no-prompt", "--output", "json"]
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.returncode:
        raise DeploymentError(result.stderr.strip() or f"azd failed: {args[0]}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DeploymentError("azd did not return valid JSON.") from exc


def github_owner_from_remote(remote_url):
    if remote_url.startswith("git@github.com:"):
        path = remote_url.split(":", 1)[1]
    else:
        parsed = urlparse(remote_url)
        if parsed.hostname not in ("github.com", "www.github.com"):
            raise DeploymentError("El remoto origin de knowledge-base-poc debe ser de GitHub.")
        path = parsed.path.lstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise DeploymentError("No se pudo obtener el propietario de GitHub desde origin.")
    return parts[0]


def github_owner():
    configured_owner = os.environ.get("BRAIN_GITHUB_OWNER")
    if configured_owner:
        if "/" in configured_owner or configured_owner.strip() != configured_owner:
            raise DeploymentError("BRAIN_GITHUB_OWNER debe ser solo el nombre del propietario.")
        return configured_owner

    repository_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ["git", "-C", str(repository_root), "remote", "get-url", "origin"],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise DeploymentError(
            result.stderr.strip() or "No se pudo leer el remoto origin de knowledge-base-poc."
        )
    return github_owner_from_remote(result.stdout.strip())


def github_owner_identity(owner):
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", owner):
        raise DeploymentError("El propietario de GitHub no tiene un nombre válido.")
    result = subprocess.run(
        ["gh", "api", f"users/{owner}", "--jq", "{id,login}"],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise DeploymentError(result.stderr.strip() or "No se pudo consultar el propietario GitHub.")
    try:
        identity = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DeploymentError("GitHub no devolvió datos válidos del propietario.") from exc
    login = identity.get("login")
    owner_id = identity.get("id")
    if (not isinstance(login, str) or login.lower() != owner.lower()
            or type(owner_id) is not int or owner_id <= 0):
        raise DeploymentError("GitHub no devolvió el nombre y el ID del propietario esperados.")
    return login, owner_id


def ensure_publisher_application(display_name):
    applications = az("ad", "app", "list", "--display-name", display_name)
    applications = [
        app for app in applications if app.get("displayName") == display_name
    ]
    if len(applications) > 1:
        raise DeploymentError(f"Hay varias aplicaciones Entra llamadas {display_name}.")
    if applications:
        application = applications[0]
    else:
        application = az(
            "ad", "app", "create",
            "--display-name", display_name,
            "--sign-in-audience", "AzureADMyOrg",
        )
    if not application.get("id") or not application.get("appId"):
        raise DeploymentError("Entra no devolvió los identificadores de la aplicación.")
    return application["id"], application["appId"]


def ensure_publisher_service_principal(app_id):
    principals = az("ad", "sp", "list", "--filter", f"appId eq '{app_id}'")
    if len(principals) > 1:
        raise DeploymentError("La aplicación tiene varios service principals en este tenant.")
    if principals:
        principal = principals[0]
    else:
        principal = az("ad", "sp", "create", "--id", app_id)
    if not principal.get("id"):
        raise DeploymentError("Entra no devolvió el object ID del service principal.")
    return principal["id"]


def ensure_github_federation(app_object_id, owner, owner_id):
    url = f"https://graph.microsoft.com/beta/applications/{app_object_id}/federatedIdentityCredentials"
    expected = {
        "name": GITHUB_FEDERATION_NAME,
        "issuer": GITHUB_OIDC_ISSUER,
        "audiences": [GITHUB_OIDC_AUDIENCE],
        "claimsMatchingExpression": {
            "value": (
                f"claims['sub'] matches 'repo:{owner}*:ref:refs/heads/main' "
                f"and claims['repository_owner_id'] eq '{owner_id}'"
            ),
            "languageVersion": 1,
        },
    }
    response = az("rest", "--method", "get", "--url", f"{url}?$top=100")
    if response.get("@odata.nextLink"):
        raise DeploymentError("La lista de credenciales federadas está incompleta.")
    existing = next(
        (credential for credential in response["value"]
         if credential["name"] == GITHUB_FEDERATION_NAME),
        None,
    )
    if existing:
        if (existing.get("issuer") != expected["issuer"]
                or existing.get("subject")
                or set(existing.get("audiences") or []) != set(expected["audiences"])
                or existing.get("claimsMatchingExpression") != expected["claimsMatchingExpression"]):
            raise DeploymentError(
                f"La credencial federada {GITHUB_FEDERATION_NAME} existe con una "
                "configuración diferente; revísala antes de continuar."
            )
        return
    az("rest", "--method", "post", "--url", url, "--body", json.dumps(expected))


def ensure_publisher_role(service_principal_id, container_scope):
    assignments = az(
        "role", "assignment", "list",
        "--assignee-object-id", service_principal_id,
        "--scope", container_scope,
    )
    has_role = any(
        assignment.get("roleDefinitionName") == PUBLISHER_ROLE
        and assignment.get("scope", "").rstrip("/").lower()
        == container_scope.rstrip("/").lower()
        for assignment in assignments
    )
    if has_role:
        return
    az(
        "role", "assignment", "create",
        "--assignee-object-id", service_principal_id,
        "--assignee-principal-type", "ServicePrincipal",
        "--role", PUBLISHER_ROLE,
        "--scope", container_scope,
    )


def ensure_github_publisher(resource_group, storage_id, owner, owner_id, graph_storage_id=None):
    storage_name = storage_id.rsplit("/", 1)[-1]
    app_object_id, app_id = ensure_publisher_application(
        f"{PUBLISHER_APP_PREFIX}-{storage_name}"
    )
    service_principal_id = ensure_publisher_service_principal(app_id)
    ensure_github_federation(app_object_id, owner, owner_id)
    container_scope = f"{storage_id}/blobServices/default/containers/{CONTAINER_NAME}"
    ensure_publisher_role(service_principal_id, container_scope)
    if graph_storage_id:
        graph_scope = f"{graph_storage_id}/blobServices/default/containers/{GRAPH_CONTAINER_NAME}"
        ensure_publisher_role(service_principal_id, graph_scope)
    return app_id


def rest(method, endpoint, path, body=None, create_only=False, api_version=API_VERSION):
    args = [
        "rest", "--method", method, "--resource", SEARCH_RESOURCE,
        "--url", f"{endpoint}/{path}?api-version={api_version}",
    ]
    if body is not None:
        args += ["--body", json.dumps(body), "--headers", "Content-Type=application/json",
                 "Prefer=return=representation"]
        if create_only:
            args.append("If-None-Match=*")
    for attempt in range(13):
        try:
            return az(*args)
        except DeploymentError as exc:
            message = str(exc)
            if attempt == 12 or not ("403" in message or "Forbidden" in message):
                raise
            print("Esperando la propagación de permisos de Search (máximo 2 minutos)...",
                  file=sys.stderr)
            time.sleep(10)


def source_definition(storage_id):
    return {
        "name": SOURCE_NAME,
        "kind": "azureBlob",
        "description": "Documents from GitHub repositories.",
        "azureBlobParameters": {
            "connectionString": f"ResourceId={storage_id}",
            "containerName": CONTAINER_NAME,
            "isADLSGen2": False,
            "ingestionParameters": {
                "contentExtractionMode": "minimal",
                "disableImageVerbalization": True,
                "ingestionSchedule": {"interval": "PT1H"},
            },
        },
    }


def base_definition():
    return {
        "name": BASE_NAME,
        "knowledgeSources": [{"name": SOURCE_NAME}],
        "retrievalReasoningEffort": {"kind": "minimal"},
        "outputMode": "extractiveData",
    }


def ensure_source(endpoint, storage_id):
    sources = rest("get", endpoint, "knowledgesources")["value"]
    if not any(item["name"] == SOURCE_NAME for item in sources):
        rest("put", endpoint, f"knowledgesources('{SOURCE_NAME}')",
             source_definition(storage_id), create_only=True)
    source = rest("get", endpoint, f"knowledgesources('{SOURCE_NAME}')")
    params = source.get("azureBlobParameters") or {}
    ingestion = params.get("ingestionParameters") or {}
    if (source.get("kind") != "azureBlob"
            or params.get("containerName") != CONTAINER_NAME
            or params.get("folderPath")
            or params.get("isADLSGen2")
            or ingestion.get("contentExtractionMode") != "minimal"
            or ingestion.get("disableImageVerbalization") is not True
            or (ingestion.get("ingestionSchedule") or {}).get("interval") != "PT1H"
            or ingestion.get("embeddingModel")
            or ingestion.get("chatCompletionModel")):
        raise DeploymentError(f"{SOURCE_NAME} ya existe con una configuración diferente; "
                              "revísala antes de continuar.")
    connection = params.get("connectionString")
    if connection and "REDACTED" not in connection.upper():
        if connection.rstrip(";").lower() != f"ResourceId={storage_id}".lower():
            raise DeploymentError(f"{SOURCE_NAME} apunta a otra cuenta de almacenamiento.")
    else:
        print("Aviso: Search oculta la conexión; comprueba el origen de la fuente si ya existía.",
              file=sys.stderr)


def ensure_base(endpoint):
    bases = rest("get", endpoint, "knowledgebases")["value"]
    if not any(item["name"] == BASE_NAME for item in bases):
        rest("put", endpoint, f"knowledgebases('{BASE_NAME}')",
             base_definition(), create_only=True)
    base = rest("get", endpoint, f"knowledgebases('{BASE_NAME}')")
    sources = base.get("knowledgeSources") or []
    if ([source.get("name") for source in sources] != [SOURCE_NAME]
            or (base.get("retrievalReasoningEffort") or {}).get("kind") != "minimal"
            or base.get("outputMode") != "extractiveData"
            or base.get("models")):
        raise DeploymentError(f"{BASE_NAME} ya existe con una configuración diferente; "
                              "revísala antes de continuar.")


def graph_model(endpoint, deployment):
    return {
        "kind": "azureOpenAI",
        "azureOpenAIParameters": {
            "resourceUri": endpoint,
            "deploymentId": deployment,
            "modelName": deployment,
        },
    }


def graph_source_definition(storage_id, model_endpoint):
    ontology = json.loads(Path(__file__).with_name("graph-ontology.json").read_text(
        encoding="utf-8"
    ))
    return {
        "name": GRAPH_SOURCE_NAME,
        "kind": "azureBlob",
        "description": "Source-independent, evidence-backed system relationships.",
        "resultsProcessing": "none",
        "azureBlobParameters": {
            "connectionString": f"ResourceId={storage_id}",
            "containerName": GRAPH_CONTAINER_NAME,
            "isADLSGen2": False,
            "ingestionParameters": {
                "contentExtractionMode": "minimal",
                "disableImageVerbalization": True,
                "ingestionSchedule": {"interval": "PT1H"},
                "chatCompletionModel": graph_model(model_endpoint, "gpt-5"),
                "embeddingModel": graph_model(model_endpoint, "text-embedding-3-large"),
                "cache": {
                    "storageConnectionString": f"ResourceId={storage_id}",
                    "enableReprocessing": True,
                },
            },
            "graphExtraction": {
                "graphName": "system-relationships",
                "pageDegreeOfParallelism": 2,
                "ontology": {
                    "kind": "inline",
                    "name": "system-relationships-v1",
                    "value": json.dumps(ontology, ensure_ascii=False, separators=(",", ":")),
                },
            },
        },
    }


def graph_base_definition(model_endpoint):
    return {
        "name": GRAPH_BASE_NAME,
        "knowledgeSources": [{"name": SOURCE_NAME}, {"name": GRAPH_SOURCE_NAME}],
        "models": [graph_model(model_endpoint, "gpt-5.6-sol")],
        "retrievalReasoningEffort": {"kind": "medium"},
        "outputMode": "extractiveData",
        "retrievalInstructions": (
            "For questions about entities and their relationships, use graph_search.\n"
            "Use document search to clarify technical context and identify possible\n"
            "alternative names or identifiers.\n\n"
            "If the initial graph search returns insufficient results, use relevant\n"
            "document evidence to refine the names or identifiers and, when possible,\n"
            "search the graph again.\n\n"
            "Do not assume that similar names identify the same entity. Distinguish\n"
            "relationships returned by the graph from conclusions inferred from documents.\n"
            "If evidence is insufficient or conflicting, state the limitation."
        ),
    }


def verify_graph_object(actual, expected, path=""):
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            raise DeploymentError(f"Configuración diferente en {path}; revísala antes de continuar.")
        for key, value in expected.items():
            verify_graph_object(actual.get(key), value, f"{path}.{key}" if path else key)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise DeploymentError(f"Configuración diferente en {path}; revísala antes de continuar.")
        for index, value in enumerate(expected):
            verify_graph_object(actual[index], value, f"{path}[{index}]")
    elif path.endswith(("connectionString", "storageConnectionString")):
        if not isinstance(actual, str) or "REDACTED" in actual.upper():
            print(f"Aviso: Search oculta {path}; comprueba la cuenta manualmente.", file=sys.stderr)
        elif actual.rstrip(";").lower() != expected.rstrip(";").lower():
            raise DeploymentError(f"Configuración diferente en {path}; revísala antes de continuar.")
    elif path.endswith("ontology.value"):
        try:
            matches = json.loads(actual) == json.loads(expected)
        except (ValueError, TypeError):
            matches = False
        if not matches:
            raise DeploymentError(f"Configuración diferente en {path}; revísala antes de continuar.")
    elif actual != expected:
        raise DeploymentError(f"Configuración diferente en {path}; revísala antes de continuar.")


def ensure_graph_object(endpoint, collection, expected):
    options = {"api_version": GRAPH_API_VERSION}
    name = expected["name"]
    objects = rest("get", endpoint, collection, **options)["value"]
    path = f"{collection}('{name}')"
    if not any(item["name"] == name for item in objects):
        rest("put", endpoint, path, expected, create_only=True, **options)
    actual = rest("get", endpoint, path, **options)
    verify_graph_object(actual, expected)


def ensure_graph_models(resource_group, foundry_name):
    for name in ("gpt-5", "text-embedding-3-large", "gpt-5.6-sol"):
        deployment = az("cognitiveservices", "account", "deployment", "show",
                        "--resource-group", resource_group, "--name", foundry_name,
                        "--deployment-name", name)
        if (deployment.get("properties", {}).get("model", {}).get("name") != name
                or deployment.get("properties", {}).get("provisioningState") != "Succeeded"):
            raise DeploymentError(f"El despliegue de modelo {name} no está listo o no coincide.")


def connection_properties(name, endpoint_args):
    connection = azd("ai", "connection", "show", name, *endpoint_args)
    connection_id = connection.get("id")
    if not connection_id or not connection_id.startswith("/subscriptions/"):
        raise DeploymentError(f"No se pudo obtener el ID de la conexión {name}.")
    response = az(
        "rest", "--method", "get",
        "--url", f"https://management.azure.com{connection_id}?api-version=2025-06-01",
    )
    return response.get("properties") or {}


def toolbox_matches(toolbox, expected_tools):
    version = toolbox.get("version") or {}
    tools = version.get("tools")
    return (
        isinstance(tools, list)
        and tools == expected_tools
        and not version.get("skills")
        and not version.get("policies")
        and not version.get("metadata")
    )


def ensure_github_toolbox(resource_group, foundry_name, project_name):
    account = az("cognitiveservices", "account", "show",
                 "--resource-group", resource_group, "--name", foundry_name)
    foundry_endpoint = (account.get("properties", {}).get("endpoints") or {}).get(
        "AI Foundry API"
    )
    if not foundry_endpoint or urlparse(foundry_endpoint).scheme != "https":
        raise DeploymentError("No se pudo obtener el endpoint HTTPS de Foundry.")
    project_endpoint = f"{foundry_endpoint.rstrip('/')}/api/projects/{project_name}"
    endpoint_args = ("--project-endpoint", project_endpoint)
    connections = azd("ai", "connection", "list", *endpoint_args)
    if not any(item.get("name") == GITHUB_MCP_CONNECTION for item in connections):
        azd(
            "ai", "connection", "create", GITHUB_MCP_CONNECTION,
            "--kind", "remote-tool",
            "--target", GITHUB_MCP_URL,
            "--auth-type", "oauth2",
            "--connector-name", GITHUB_MCP_CONNECTOR,
            "--metadata", "type=catalog_MCP",
            "--metadata", f"toolEntityId={GITHUB_MCP_ENTITY}",
            *endpoint_args,
        )
    properties = connection_properties(GITHUB_MCP_CONNECTION, endpoint_args)
    metadata = properties.get("metadata") or {}
    if (properties.get("category") != "RemoteTool"
            or properties.get("authType") != "OAuth2"
            or properties.get("target", "").rstrip("/") != GITHUB_MCP_URL
            or properties.get("connectorName") != GITHUB_MCP_CONNECTOR
            or metadata.get("type") != "catalog_MCP"
            or metadata.get("toolEntityId") != GITHUB_MCP_ENTITY):
        raise DeploymentError(
            f"La conexión {GITHUB_MCP_CONNECTION} tiene una configuración diferente; revísala."
        )

    definition_file = Path(__file__).with_name("github-toolbox.json")
    definition = json.loads(definition_file.read_text(encoding="utf-8"))
    toolboxes = azd("ai", "toolbox", "list", *endpoint_args)["toolboxes"]
    if not any(item.get("name") == GITHUB_TOOLBOX for item in toolboxes):
        azd("ai", "toolbox", "create", GITHUB_TOOLBOX,
            "--from-file", str(definition_file), *endpoint_args)
    toolbox = azd("ai", "toolbox", "show", GITHUB_TOOLBOX, *endpoint_args)
    expected_tools = definition["tools"]
    promote = False
    if not toolbox_matches(toolbox, expected_tools):
        previous_tools = copy.deepcopy(expected_tools)
        next(tool for tool in previous_tools if tool.get("type") == "mcp")[
            "require_approval"
        ] = "always"
        previous_tools_with_invalid = copy.deepcopy(previous_tools)
        next(tool for tool in previous_tools_with_invalid if tool.get("type") == "mcp")[
            "allowed_tools"
        ].insert(0, "get_repository_tree")
        previous_versions = [
            previous_tools,
            previous_tools_with_invalid,
            [{"type": "toolbox_search_preview"}, *previous_tools],
            [{"type": "toolbox_search_preview"}, *previous_tools_with_invalid],
        ]
        if not any(toolbox_matches(toolbox, tools) for tools in previous_versions):
            raise DeploymentError(
                f"El toolbox {GITHUB_TOOLBOX} tiene una configuración diferente; revísalo."
            )
        versions = azd("ai", "toolbox", "versions", "list",
                       GITHUB_TOOLBOX, *endpoint_args)["versions"]
        candidate = None
        for item in reversed(versions):
            existing = azd("ai", "toolbox", "show", GITHUB_TOOLBOX,
                           "--version", str(item["version"]), *endpoint_args)
            if toolbox_matches(existing, expected_tools):
                candidate = existing
                break
        if candidate is None:
            created = az(
                "rest", "--method", "post", "--resource", "https://ai.azure.com",
                "--url", f"{project_endpoint}/toolboxes/{GITHUB_TOOLBOX}/versions?api-version=v1",
                "--headers", "Content-Type=application/json",
                "--body", json.dumps(definition),
            )
            if not created.get("version"):
                raise DeploymentError("Foundry no devolvió la versión creada del toolbox.")
            candidate = azd("ai", "toolbox", "show", GITHUB_TOOLBOX,
                            "--version", str(created["version"]), *endpoint_args)
            if not toolbox_matches(candidate, expected_tools):
                raise DeploymentError("La versión creada del toolbox tiene configuración diferente.")
        toolbox = candidate
        promote = True
    endpoint = toolbox.get("endpoint")
    version = (toolbox.get("version") or {}).get("version")
    if not endpoint or not version:
        raise DeploymentError("Foundry no devolvió el endpoint y la versión del toolbox.")
    if not re.fullmatch(r"[A-Za-z0-9-]+", str(version)):
        raise DeploymentError("La versión del toolbox no es válida para nombrar la conexión.")
    connection_name = f"{GITHUB_TOOLBOX_CONNECTION_PREFIX}{version}"
    connections = azd("ai", "connection", "list", *endpoint_args)
    if not any(item.get("name") == connection_name for item in connections):
        azd(
            "ai", "connection", "create", connection_name,
            "--kind", "remote-tool",
            "--target", endpoint,
            "--auth-type", "user-entra-token",
            "--audience", "https://ai.azure.com",
            "--metadata", "type=toolbox_MCP",
            "--metadata", f"toolboxName={GITHUB_TOOLBOX}",
            "--metadata", f"toolboxVersion={version}",
            *endpoint_args,
        )
    properties = connection_properties(connection_name, endpoint_args)
    metadata = properties.get("metadata") or {}
    if (properties.get("category") != "RemoteTool"
            or properties.get("authType") != "UserEntraToken"
            or properties.get("target") != endpoint
            or properties.get("audience") != "https://ai.azure.com"
            or metadata.get("type") != "toolbox_MCP"
            or metadata.get("toolboxName") != GITHUB_TOOLBOX
            or metadata.get("toolboxVersion") != str(version)):
        raise DeploymentError(
            f"La conexión {connection_name} tiene una configuración diferente; "
            "revísala sin modificar conexiones usadas por otras versiones."
        )
    if promote:
        azd("ai", "toolbox", "publish", GITHUB_TOOLBOX, str(version), *endpoint_args)
        published = azd("ai", "toolbox", "show", GITHUB_TOOLBOX, *endpoint_args)
        if ((published.get("version") or {}).get("version") != str(version)
                or not toolbox_matches(published, expected_tools)
                or published.get("endpoint") != endpoint):
            raise DeploymentError("La versión publicada del toolbox no coincide con la esperada.")
    return endpoint, connection_name


def deploy(resource_group):
    account = az("account", "show")
    if account["user"]["type"] != "user":
        raise DeploymentError("Se requiere una sesión interactiva de usuario de Azure CLI.")
    owner, owner_id = github_owner_identity(github_owner())
    principal_id = az("ad", "signed-in-user", "show", "--query", "id")
    if not principal_id:
        raise DeploymentError("No se pudo obtener el object ID del usuario de Entra.")

    exists = az("group", "exists", "--name", resource_group)
    if exists:
        location = az("group", "show", "--name", resource_group, "--query", "location")
    else:
        location = "swedencentral"
        az("group", "create", "--name", resource_group, "--location", location)

    print(f"Suscripción: {account['name']} ({account['id']}); "
          f"grupo: {resource_group}; región: {location}", flush=True)
    result = az(
        "deployment", "group", "create",
        "--resource-group", resource_group,
        "--name", "brain-infra",
        "--template-file", str(Path(__file__).with_name("main.bicep")),
        "--parameters", f"principalId={principal_id}", f"location={location}",
    )
    outputs = result["properties"]["outputs"]
    endpoint = outputs["searchEndpoint"]["value"]
    storage_id = outputs["storageId"]["value"]
    graph_storage_id = outputs["graphStorageId"]["value"]
    publisher_client_id = ensure_github_publisher(
        resource_group, storage_id, owner, owner_id, graph_storage_id
    )
    ensure_source(endpoint, storage_id)
    ensure_base(endpoint)
    foundry_name = outputs["foundryName"]["value"]
    ensure_graph_models(resource_group, foundry_name)
    model_endpoint = f"https://{foundry_name}.openai.azure.com"
    ensure_graph_object(endpoint, "knowledgesources",
                        graph_source_definition(graph_storage_id, model_endpoint))
    ensure_graph_object(endpoint, "knowledgebases", graph_base_definition(model_endpoint))
    toolbox_endpoint, toolbox_connection = ensure_github_toolbox(
        resource_group, outputs["foundryName"]["value"], outputs["projectName"]["value"]
    )
    print(f"Storage: {outputs['storageName']['value']}/{outputs['containerName']['value']}")
    print(f"Storage del grafo: {outputs['graphStorageName']['value']}/{GRAPH_CONTAINER_NAME}")
    print(f"Foundry: {outputs['foundryName']['value']}; proyecto: "
          f"{outputs['projectName']['value']}")
    print(f"Search: {endpoint}; knowledge source: {SOURCE_NAME}; knowledge base: {BASE_NAME}")
    print(f"Fuente de grafo: {GRAPH_SOURCE_NAME}; knowledge base de prueba: {GRAPH_BASE_NAME}")
    print(f"GitHub MCP toolbox: {toolbox_endpoint}")
    print(f"Conexión para el agente: {toolbox_connection}")
    print("Cada usuario debe autorizar el conector GitHub mediante OAuth antes de usarlo.")
    print("Variables de GitHub Actions para configurar en los cinco repositorios:")
    print(f"  BRAIN_AZURE_CLIENT_ID={publisher_client_id}")
    print(f"  BRAIN_AZURE_TENANT_ID={account['tenantId']}")
    print(f"  BRAIN_AZURE_SUBSCRIPTION_ID={account['id']}")
    print(f"  BRAIN_STORAGE_ACCOUNT_NAME={outputs['storageName']['value']}")
    print(f"  BRAIN_GRAPH_STORAGE_ACCOUNT_NAME={outputs['graphStorageName']['value']}")
    print("No se crea un client secret: GitHub Actions se autentica con OIDC.")
    print("Configuración creada. La indexación es asíncrona; revisa su estado en Search.")


def main():
    if len(sys.argv) != 2 or not sys.argv[1].strip() or sys.argv[1].startswith("-"):
        print(f"Uso: python3 {Path(sys.argv[0]).name} <resource-group>", file=sys.stderr)
        return 2
    try:
        deploy(sys.argv[1])
    except (DeploymentError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"Error: falta un programa necesario: {exc.filename}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
