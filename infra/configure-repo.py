#!/usr/bin/env python3
"""Configure the GitHub Actions variables used to publish knowledge documents."""

import argparse
import json
import re
import subprocess
import sys
from uuid import UUID

from deploy import DeploymentError, PUBLISHER_APP_PREFIX, az


def github(*args):
    result = subprocess.run(["gh", *args], text=True, capture_output=True, check=False)
    if result.returncode:
        raise DeploymentError(result.stderr.strip() or "GitHub CLI ha fallado.")
    return result.stdout


def repository_name(value):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", value):
        raise argparse.ArgumentTypeError("Usa el formato OWNER/REPOSITORIO de GitHub.")
    if value.split("/")[1] in (".", "..") or value.endswith(".git"):
        raise argparse.ArgumentTypeError("Usa el nombre del repositorio, sin .git.")
    return value


def client_id(value):
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("El App ID debe ser un UUID válido.") from exc


def resource_group(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("Indica un grupo de recursos no vacío.")
    return value


def choose_storage(resource_group, requested_name):
    accounts = az("storage", "account", "list", "--resource-group", resource_group)
    if requested_name:
        accounts = [account for account in accounts if account["name"] == requested_name]
    if len(accounts) != 1:
        raise DeploymentError(
            "No se encontró una única cuenta de Storage en el grupo. "
            "Indica la cuenta con --storage-account."
        )
    return accounts[0]["name"]


def choose_application(storage_name, requested_id):
    if requested_id:
        application_id = requested_id
    else:
        display_name = f"{PUBLISHER_APP_PREFIX}-{storage_name}"
        applications = az("ad", "app", "list", "--display-name", display_name)
        matches = [app for app in applications if app.get("displayName") == display_name]
        if len(matches) != 1 or not matches[0].get("appId"):
            raise DeploymentError(
                f"No se encontró una única aplicación {display_name}. "
                "Proporciona su App ID con --app-id."
            )
        application_id = matches[0]["appId"]

    principal = az("ad", "sp", "show", "--id", application_id)
    if principal.get("appId", "").lower() != application_id.lower():
        raise DeploymentError("La aplicación no tiene un service principal en el tenant activo.")
    return application_id


def configure(repository, resource_group, storage_name, application_id, overwrite,
              graph_storage_name=None):
    account = az("account", "show")
    storage_name = choose_storage(resource_group, storage_name)
    application_id = choose_application(storage_name, application_id)
    if not graph_storage_name:
        if not storage_name.startswith("stbrain"):
            raise DeploymentError("Indica la cuenta del grafo con --graph-storage-account.")
        graph_storage_name = f"stgraph{storage_name[len('stbrain'):]}"
    graph_storage_name = choose_storage(resource_group, graph_storage_name)
    if graph_storage_name == storage_name:
        raise DeploymentError("La cuenta del grafo debe ser distinta de la cuenta documental.")
    repo = json.loads(github(
        "repo", "view", repository, "--json", "nameWithOwner"
    ))["nameWithOwner"]
    values = {
        "BRAIN_AZURE_CLIENT_ID": application_id,
        "BRAIN_AZURE_TENANT_ID": account["tenantId"],
        "BRAIN_AZURE_SUBSCRIPTION_ID": account["id"],
        "BRAIN_STORAGE_ACCOUNT_NAME": storage_name,
        "BRAIN_GRAPH_STORAGE_ACCOUNT_NAME": graph_storage_name,
    }
    existing = {
        item["name"]: item["value"]
        for item in json.loads(github(
            "variable", "list", "--repo", repo, "--json", "name,value"
        ))
    }
    conflicts = [
        name for name, value in values.items()
        if name in existing and existing[name] != value
    ]
    if conflicts and not overwrite:
        raise DeploymentError(
            f"Existen variables con valores diferentes: {', '.join(conflicts)}. "
            "Revisa los valores y usa --overwrite para sustituirlos."
        )

    for name, value in values.items():
        if existing.get(name) != value:
            github("variable", "set", name, "--repo", repo, "--body", value)

    actual = {
        item["name"]: item["value"]
        for item in json.loads(github(
            "variable", "list", "--repo", repo, "--json", "name,value"
        ))
    }
    missing = [name for name, value in values.items() if actual.get(name) != value]
    if missing:
        raise DeploymentError(f"No se pudieron verificar estas variables: {', '.join(missing)}.")
    print(f"Variables de Actions configuradas y verificadas en {repo}.")
    print("Comprueba que la aplicación tenga OIDC para este repositorio y acceso al contenedor.")


def main():
    parser = argparse.ArgumentParser(
        description="Configura las variables de GitHub Actions para publicar en Blob."
    )
    parser.add_argument("repository", type=repository_name, help="Repositorio OWNER/REPO")
    parser.add_argument("--app-id", type=client_id, help="Application (client) ID de Entra")
    parser.add_argument("--resource-group", required=True, type=resource_group,
                        help="Grupo de recursos de la cuenta Storage")
    parser.add_argument("--storage-account", help="Cuenta de Storage si hay varias en el grupo")
    parser.add_argument("--graph-storage-account", help="Cuenta Storage independiente del grafo")
    parser.add_argument("--overwrite", action="store_true",
                        help="Sustituye variables existentes con valores diferentes")
    args = parser.parse_args()
    try:
        configure(args.repository, args.resource_group, args.storage_account,
                  args.app_id, args.overwrite, args.graph_storage_account)
    except (DeploymentError, KeyError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"Error: falta un programa necesario: {exc.filename}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
