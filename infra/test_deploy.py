import contextlib
import io
import json
import subprocess
import unittest
from unittest.mock import patch

import deploy


class KnowledgeObjectTests(unittest.TestCase):
    def setUp(self):
        self.storage_id = "/subscriptions/test/resourceGroups/rg/providers/Microsoft.Storage/storageAccounts/test"
        self.objects = {"knowledgesources": {}, "knowledgebases": {}}
        self.puts = []

    def rest(self, method, endpoint, path, body=None, create_only=False, api_version=None):
        collection = path.split("(")[0]
        if method == "put":
            self.assertTrue(create_only)
            self.puts.append(body["name"])
            self.objects[collection][body["name"]] = body
            return body
        if "(" in path:
            name = path.split("'")[1]
            return self.objects[collection][name]
        return {"value": list(self.objects[collection].values())}

    def test_create_and_repeat_without_overwriting(self):
        with patch.object(deploy, "rest", side_effect=self.rest):
            for _ in range(2):
                deploy.ensure_source("https://search", self.storage_id)
                deploy.ensure_base("https://search")
        self.assertEqual(self.puts, ["ks-github", "kb-brain"])
        source = self.objects["knowledgesources"]["ks-github"]["azureBlobParameters"]
        self.assertEqual(source["connectionString"], f"ResourceId={self.storage_id}")
        self.assertEqual(source["ingestionParameters"]["ingestionSchedule"]["interval"], "PT1H")

    def test_existing_source_with_different_storage_fails(self):
        source = deploy.source_definition("/subscriptions/other")
        self.objects["knowledgesources"][deploy.SOURCE_NAME] = source
        with patch.object(deploy, "rest", side_effect=self.rest):
            with self.assertRaisesRegex(deploy.DeploymentError, "otra cuenta"):
                deploy.ensure_source("https://search", self.storage_id)
        self.assertEqual(self.puts, [])

    def test_existing_base_with_extra_source_fails(self):
        base = deploy.base_definition()
        base["knowledgeSources"].append({"name": "another-source"})
        self.objects["knowledgebases"][deploy.BASE_NAME] = base
        with patch.object(deploy, "rest", side_effect=self.rest):
            with self.assertRaisesRegex(deploy.DeploymentError, "configuración diferente"):
                deploy.ensure_base("https://search")
        self.assertEqual(self.puts, [])

    def test_redacted_source_emits_warning(self):
        source = deploy.source_definition(self.storage_id)
        source["azureBlobParameters"]["connectionString"] = "<REDACTED>"
        self.objects["knowledgesources"][deploy.SOURCE_NAME] = source
        stderr = io.StringIO()
        with patch.object(deploy, "rest", side_effect=self.rest), contextlib.redirect_stderr(stderr):
            deploy.ensure_source("https://search", self.storage_id)
        self.assertIn("Search oculta la conexión", stderr.getvalue())

    def test_graph_objects_are_created_once_and_conflicts_are_rejected(self):
        source = deploy.graph_source_definition(self.storage_id, "https://models")
        base = deploy.graph_base_definition("https://models")
        with patch.object(deploy, "rest", side_effect=self.rest):
            for _ in range(2):
                deploy.ensure_graph_object("https://search", "knowledgesources", source)
                deploy.ensure_graph_object("https://search", "knowledgebases", base)
            self.objects["knowledgesources"]["ks-graph"]["azureBlobParameters"][
                "ingestionParameters"]["cache"]["enableReprocessing"] = False
            with self.assertRaisesRegex(deploy.DeploymentError, "enableReprocessing"):
                deploy.ensure_graph_object(
                    "https://search", "knowledgesources",
                    deploy.graph_source_definition(self.storage_id, "https://models")
                )
        self.assertEqual(self.puts, ["ks-graph", "kb-brain-graph"])

    def test_graph_base_uses_retrieval_model_and_medium_effort(self):
        base = deploy.graph_base_definition("https://models")
        model = base["models"][0]["azureOpenAIParameters"]
        self.assertEqual(model["deploymentId"], "gpt-5.6-sol")
        self.assertEqual(model["modelName"], "gpt-5.6-sol")
        self.assertEqual(base["retrievalReasoningEffort"], {"kind": "medium"})
        self.assertEqual(
            base["retrievalInstructions"],
            "For questions about entities and their relationships, use graph_search.\n"
            "Use document search to clarify technical context and identify possible\n"
            "alternative names or identifiers.\n\n"
            "If the initial graph search returns insufficient results, use relevant\n"
            "document evidence to refine the names or identifiers and, when possible,\n"
            "search the graph again.\n\n"
            "Do not assume that similar names identify the same entity. Distinguish\n"
            "relationships returned by the graph from conclusions inferred from documents.\n"
            "If evidence is insufficient or conflicting, state the limitation.",
        )

        with patch.object(deploy, "az") as az:
            az.side_effect = lambda *args: {
                "properties": {
                    "model": {"name": args[-1]},
                    "provisioningState": "Succeeded",
                }
            }
            deploy.ensure_graph_models("rg", "foundry")
        self.assertEqual(
            [call.args[-1] for call in az.call_args_list],
            ["gpt-5", "text-embedding-3-large", "gpt-5.6-sol"],
        )

    def test_graph_ontology_and_model_changes_are_not_overwritten(self):
        source = deploy.graph_source_definition(self.storage_id, "https://models")
        actual = deploy.graph_source_definition(self.storage_id, "https://models")
        actual["azureBlobParameters"]["graphExtraction"]["ontology"]["value"] = "{}"
        with self.assertRaisesRegex(deploy.DeploymentError, "ontology.value"):
            deploy.verify_graph_object(actual, source)
        actual = deploy.graph_base_definition("https://models")
        actual["models"][0]["azureOpenAIParameters"]["deploymentId"] = "other"
        with self.assertRaisesRegex(deploy.DeploymentError, "deploymentId"):
            deploy.verify_graph_object(actual, deploy.graph_base_definition("https://models"))
        actual = deploy.graph_base_definition("https://models")
        actual["retrievalReasoningEffort"]["kind"] = "low"
        with self.assertRaisesRegex(deploy.DeploymentError, "retrievalReasoningEffort.kind"):
            deploy.verify_graph_object(actual, deploy.graph_base_definition("https://models"))
        actual = deploy.graph_base_definition("https://models")
        actual["retrievalInstructions"] = "Different instructions"
        with self.assertRaisesRegex(deploy.DeploymentError, "retrievalInstructions"):
            deploy.verify_graph_object(actual, deploy.graph_base_definition("https://models"))


class PublisherIdentityTests(unittest.TestCase):
    def test_owner_is_parsed_from_github_https_and_ssh_remotes(self):
        self.assertEqual(
            deploy.github_owner_from_remote("https://github.com/example/knowledge-base-poc.git"),
            "example",
        )
        self.assertEqual(
            deploy.github_owner_from_remote("git@github.com:example/knowledge-base-poc.git"),
            "example",
        )
        with self.assertRaisesRegex(deploy.DeploymentError, "GitHub"):
            deploy.github_owner_from_remote("https://example.com/knowledge-base-poc.git")

    def test_application_is_created_without_a_client_secret(self):
        with patch.object(deploy, "az", side_effect=[
            [],
            {"id": "app-object-id", "appId": "client-id", "displayName": "publisher"},
        ]) as az:
            self.assertEqual(
                deploy.ensure_publisher_application("publisher"),
                ("app-object-id", "client-id"),
            )
        self.assertEqual(az.call_count, 2)
        self.assertFalse(any("password" in arg.lower() or "secret" in arg.lower()
                             for call in az.call_args_list for arg in call.args))

    def test_flexible_federation_is_created_for_owner_and_main(self):
        with patch.object(deploy, "az", side_effect=[{"value": []}, {}]) as az:
            deploy.ensure_github_federation("app-object-id", "example", 123456)
        credential = json.loads(az.call_args.args[-1])
        self.assertEqual(credential["issuer"], "https://token.actions.githubusercontent.com")
        self.assertEqual(credential["audiences"], ["api://AzureADTokenExchange"])
        self.assertNotIn("subject", credential)
        self.assertEqual(credential["claimsMatchingExpression"], {
            "value": "claims['sub'] matches 'repo:example*:ref:refs/heads/main' "
                     "and claims['repository_owner_id'] eq '123456'",
            "languageVersion": 1,
        })
        self.assertEqual(az.call_args.args[:3], ("rest", "--method", "post"))

    def test_existing_matching_federation_is_not_overwritten(self):
        existing = {
            "name": deploy.GITHUB_FEDERATION_NAME,
            "issuer": deploy.GITHUB_OIDC_ISSUER,
            "subject": None,
            "audiences": [deploy.GITHUB_OIDC_AUDIENCE],
            "claimsMatchingExpression": {
                "value": "claims['sub'] matches 'repo:example*:ref:refs/heads/main' "
                         "and claims['repository_owner_id'] eq '123456'",
                "languageVersion": 1,
            },
        }
        with patch.object(deploy, "az", return_value={"value": [existing]}) as az:
            deploy.ensure_github_federation("app-object-id", "example", 123456)
        az.assert_called_once()

    def test_existing_federation_with_different_owner_fails(self):
        existing = {
            "name": deploy.GITHUB_FEDERATION_NAME,
            "issuer": deploy.GITHUB_OIDC_ISSUER,
            "audiences": [deploy.GITHUB_OIDC_AUDIENCE],
            "claimsMatchingExpression": {
                "value": "claims['sub'] matches 'repo:other*:ref:refs/heads/main' "
                         "and claims['repository_owner_id'] eq '999'",
                "languageVersion": 1,
            },
        }
        with patch.object(deploy, "az", return_value={"value": [existing]}) as az:
            with self.assertRaisesRegex(deploy.DeploymentError, "configuración diferente"):
                deploy.ensure_github_federation("app-object-id", "example", 123456)
        az.assert_called_once()

    def test_github_owner_identity_is_resolved_and_validated(self):
        result = subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"id":123456,"login":"Example"}', stderr=""
        )
        with patch.object(deploy.subprocess, "run", return_value=result) as run:
            self.assertEqual(deploy.github_owner_identity("example"), ("Example", 123456))
        self.assertEqual(run.call_args.args[0][:3], ["gh", "api", "users/example"])
        with self.assertRaisesRegex(deploy.DeploymentError, "nombre válido"):
            deploy.github_owner_identity("example' or true")

    def test_existing_publisher_role_is_not_duplicated(self):
        scope = "/subscriptions/test/resourceGroups/rg/storage/container"
        assignment = {
            "roleDefinitionName": deploy.PUBLISHER_ROLE,
            "scope": scope,
        }
        with patch.object(deploy, "az", return_value=[assignment]) as az:
            deploy.ensure_publisher_role("principal-id", scope)
        az.assert_called_once()

    def test_publisher_role_is_scoped_to_the_container(self):
        scope = "/subscriptions/test/resourceGroups/rg/storage/container"
        with patch.object(deploy, "az", return_value=[]) as az:
            deploy.ensure_publisher_role("principal-id", scope)
        self.assertEqual(
            az.call_args.args,
            (
                "role", "assignment", "create",
                "--assignee-object-id", "principal-id",
                "--assignee-principal-type", "ServicePrincipal",
                "--role", "Storage Blob Data Contributor",
                "--scope", scope,
            ),
        )

    def test_graph_publisher_gets_only_the_two_container_scopes(self):
        with patch.object(deploy, "ensure_publisher_application", return_value=("app", "client")), \
                patch.object(deploy, "ensure_publisher_service_principal", return_value="principal"), \
                patch.object(deploy, "ensure_github_federation"), \
                patch.object(deploy, "ensure_publisher_role") as roles:
            deploy.ensure_github_publisher("rg", "/storage", "owner", 1, "/graph")
        self.assertEqual([call.args for call in roles.call_args_list], [
            ("principal", "/storage/blobServices/default/containers/github-knowledge"),
            ("principal", "/graph/blobServices/default/containers/graph-knowledge"),
        ])


class GitHubToolboxTests(unittest.TestCase):
    def setUp(self):
        self.endpoint = "https://foundry.example/api/projects/brain"
        self.properties = {
            "category": "RemoteTool",
            "authType": "OAuth2",
            "target": deploy.GITHUB_MCP_URL,
            "connectorName": deploy.GITHUB_MCP_CONNECTOR,
            "metadata": {
                "type": "catalog_MCP",
                "toolEntityId": deploy.GITHUB_MCP_ENTITY,
            },
        }
        with open(deploy.Path(deploy.__file__).with_name("github-toolbox.json"),
                  encoding="utf-8") as file:
            self.definition = json.load(file)
        self.definition["version"] = "1"
        self.versions = {"1": self.definition}
        self.default_version = "1"
        self.toolbox_properties = {
            "category": "RemoteTool",
            "authType": "UserEntraToken",
            "target": "https://foundry.example/toolbox/versions/1/mcp",
            "audience": "https://ai.azure.com",
            "metadata": {
                "type": "toolbox_MCP",
                "toolboxName": deploy.GITHUB_TOOLBOX,
                "toolboxVersion": "1",
            },
        }
        self.connections = []
        self.toolboxes = []
        self.created = []

    def az(self, *args):
        if args[:3] == ("cognitiveservices", "account", "show"):
            return {"properties": {"endpoints": {"AI Foundry API": "https://foundry.example/"}}}
        if args[:3] == ("rest", "--method", "get"):
            properties = (self.toolbox_properties if deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX in args[-1]
                          else self.properties)
            return {"properties": properties}
        if args[:3] == ("rest", "--method", "post"):
            version = json.loads(args[args.index("--body") + 1])
            version["version"] = "2"
            self.versions["2"] = version
            self.created.append("version")
            return {"version": "2"}
        self.fail(f"Unexpected Azure call: {args}")

    def azd(self, *args):
        self.assertIn(self.endpoint, args)
        action = args[:3]
        if action == ("ai", "connection", "list"):
            return self.connections
        if action == ("ai", "connection", "create"):
            self.created.append(args[3])
            self.connections.append({"name": args[3]})
            return {"state": "created"}
        if action == ("ai", "connection", "show"):
            return {"id": f"/subscriptions/test/resourceGroups/rg/connections/{args[3]}"}
        if action == ("ai", "toolbox", "list"):
            return {"toolboxes": self.toolboxes}
        if action == ("ai", "toolbox", "create"):
            self.created.append("toolbox")
            self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
            return {"version": "1"}
        if action == ("ai", "toolbox", "show"):
            number = args[args.index("--version") + 1] if "--version" in args else self.default_version
            return {"endpoint": f"https://foundry.example/toolbox/versions/{number}/mcp",
                    "version": self.versions[number]}
        if args[:4] == ("ai", "toolbox", "versions", "list"):
            return {"versions": [{"version": number} for number in self.versions]}
        if action == ("ai", "toolbox", "publish"):
            self.default_version = args[4]
            self.created.append("publish")
            return {}
        self.fail(f"Unexpected azd call: {args}")

    def test_create_and_reuse_without_overwriting(self):
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            for _ in range(2):
                self.assertEqual(deploy.ensure_github_toolbox("rg", "foundry", "brain"),
                                 ("https://foundry.example/toolbox/versions/1/mcp",
                                  deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "1"))
        self.assertEqual(self.created, [deploy.GITHUB_MCP_CONNECTION, "toolbox",
                                        deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "1"])

    def test_conflicting_connection_is_not_overwritten(self):
        self.connections.append({"name": deploy.GITHUB_MCP_CONNECTION})
        self.properties["connectorName"] = "another-connector"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            with self.assertRaisesRegex(deploy.DeploymentError, "conexión.*diferente"):
                deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, [])

    def test_conflicting_toolbox_connection_is_not_overwritten(self):
        self.connections.extend([{"name": deploy.GITHUB_MCP_CONNECTION},
                                 {"name": deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "1"}])
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.toolbox_properties["target"] = "https://foundry.example/other-version"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            with self.assertRaisesRegex(deploy.DeploymentError, "conexión.*diferente"):
                deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, [])

    def test_conflicting_toolbox_is_not_overwritten(self):
        self.connections.append({"name": deploy.GITHUB_MCP_CONNECTION})
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.definition["tools"][0]["headers"] = {}
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            with self.assertRaisesRegex(deploy.DeploymentError, "toolbox.*diferente"):
                deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, [])

    def test_disables_tool_search_without_repointing_existing_connection(self):
        self.connections.extend([{"name": deploy.GITHUB_MCP_CONNECTION},
                                 {"name": "brain-github-toolbox"}])
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.definition["tools"][0]["require_approval"] = "always"
        self.definition["tools"].insert(0, {"type": "toolbox_search_preview"})
        self.toolbox_properties["target"] = "https://foundry.example/toolbox/versions/2/mcp"
        self.toolbox_properties["metadata"]["toolboxVersion"] = "2"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            for _ in range(2):
                self.assertEqual(deploy.ensure_github_toolbox("rg", "foundry", "brain"),
                                 ("https://foundry.example/toolbox/versions/2/mcp",
                                  deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2"))
        self.assertEqual(self.created, ["version", deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2",
                                        "publish"])
        self.assertIn({"name": "brain-github-toolbox"}, self.connections)

    def test_disables_approval_on_existing_toolbox(self):
        self.connections.append({"name": deploy.GITHUB_MCP_CONNECTION})
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.definition["tools"][0]["require_approval"] = "always"
        self.toolbox_properties["target"] = "https://foundry.example/toolbox/versions/2/mcp"
        self.toolbox_properties["metadata"]["toolboxVersion"] = "2"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, ["version", deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2",
                                        "publish"])
        self.assertEqual(self.versions["2"]["tools"][0]["require_approval"], "never")

    def test_removes_invalid_tool_without_repointing_existing_connection(self):
        self.connections.extend([{"name": deploy.GITHUB_MCP_CONNECTION},
                                 {"name": deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "1"}])
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.definition["tools"][0]["require_approval"] = "always"
        self.definition["tools"][0]["allowed_tools"].insert(0, "get_repository_tree")
        self.toolbox_properties["target"] = "https://foundry.example/toolbox/versions/2/mcp"
        self.toolbox_properties["metadata"]["toolboxVersion"] = "2"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            for _ in range(2):
                self.assertEqual(deploy.ensure_github_toolbox("rg", "foundry", "brain"),
                                 ("https://foundry.example/toolbox/versions/2/mcp",
                                  deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2"))
        self.assertEqual(self.created, ["version", deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2",
                                        "publish"])
        self.assertIn({"name": deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "1"}, self.connections)

    def test_upgrades_legacy_toolbox_with_tool_search_and_invalid_tool(self):
        self.connections.append({"name": deploy.GITHUB_MCP_CONNECTION})
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.definition["tools"][0]["require_approval"] = "always"
        self.definition["tools"][0]["allowed_tools"].insert(0, "get_repository_tree")
        self.definition["tools"].insert(0, {"type": "toolbox_search_preview"})
        self.toolbox_properties["target"] = "https://foundry.example/toolbox/versions/2/mcp"
        self.toolbox_properties["metadata"]["toolboxVersion"] = "2"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, ["version", deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2",
                                        "publish"])

    def test_reuses_unpublished_matching_version_after_interrupted_upgrade(self):
        self.connections.append({"name": deploy.GITHUB_MCP_CONNECTION})
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.versions["2"] = json.loads(json.dumps(self.definition))
        self.versions["2"]["version"] = "2"
        self.definition["tools"][0]["require_approval"] = "always"
        self.definition["tools"] = [{"type": "toolbox_search_preview"}, *self.definition["tools"]]
        self.toolbox_properties["target"] = "https://foundry.example/toolbox/versions/2/mcp"
        self.toolbox_properties["metadata"]["toolboxVersion"] = "2"
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, [deploy.GITHUB_TOOLBOX_CONNECTION_PREFIX + "2", "publish"])

    def test_does_not_upgrade_toolbox_with_unmanaged_policy(self):
        self.connections.append({"name": deploy.GITHUB_MCP_CONNECTION})
        self.toolboxes.append({"name": deploy.GITHUB_TOOLBOX})
        self.definition["tools"][0]["require_approval"] = "always"
        self.definition["tools"].insert(0, {"type": "toolbox_search_preview"})
        self.definition["policies"] = {"rai_config": {"rai_policy_name": "custom"}}
        with patch.object(deploy, "az", side_effect=self.az), \
                patch.object(deploy, "azd", side_effect=self.azd):
            with self.assertRaisesRegex(deploy.DeploymentError, "toolbox.*diferente"):
                deploy.ensure_github_toolbox("rg", "foundry", "brain")
        self.assertEqual(self.created, [])


class AzureCallsTests(unittest.TestCase):
    @patch.object(deploy.time, "sleep")
    @patch.object(deploy, "az")
    def test_retry_forbidden_but_not_bad_request(self, az, sleep):
        az.side_effect = [deploy.DeploymentError("403 Forbidden"), {"value": []}]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(deploy.rest("get", "https://search", "knowledgesources"),
                             {"value": []})
        sleep.assert_called_once_with(10)
        az.side_effect = deploy.DeploymentError("400 Bad Request")
        with self.assertRaisesRegex(deploy.DeploymentError, "400"):
            deploy.rest("get", "https://search", "knowledgesources")

    @patch.object(deploy.time, "sleep")
    @patch.object(deploy, "az")
    def test_forbidden_retries_are_bounded(self, az, sleep):
        az.side_effect = deploy.DeploymentError("403 Forbidden")
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(deploy.DeploymentError, "403"):
                deploy.rest("get", "https://search", "knowledgesources")
        self.assertEqual(az.call_count, 13)
        self.assertEqual(sleep.call_count, 12)

    @patch.object(deploy, "az")
    def test_service_principal_is_rejected_before_resource_creation(self, az):
        az.return_value = {"user": {"type": "servicePrincipal"}}
        with self.assertRaisesRegex(deploy.DeploymentError, "sesión interactiva"):
            deploy.deploy("rg")
        self.assertEqual(az.call_count, 1)

    @patch.object(deploy, "ensure_base")
    @patch.object(deploy, "ensure_source")
    @patch.object(deploy, "ensure_github_toolbox", return_value=("https://toolbox", "connection"))
    @patch.object(deploy, "az")
    def test_new_group_uses_swedencentral(self, az, ensure_toolbox, ensure_source, ensure_base):
        outputs = {
            "storageId": {"value": "/storage/id"},
            "storageName": {"value": "storage"},
            "graphStorageId": {"value": "/graph/id"},
            "graphStorageName": {"value": "graphstorage"},
            "containerName": {"value": deploy.CONTAINER_NAME},
            "searchEndpoint": {"value": "https://search"},
            "foundryName": {"value": "foundry"},
            "projectName": {"value": "brain"},
        }
        az.side_effect = [
            {"user": {"type": "user"}, "name": "sub", "id": "sub-id",
             "tenantId": "tenant-id"},
            "principal-id",
            False,
            {},
            {"properties": {"outputs": outputs}},
        ]
        with patch.object(deploy, "github_owner", return_value="example"), \
                patch.object(deploy, "github_owner_identity", return_value=("example", 123456)), \
                patch.object(deploy, "ensure_github_publisher", return_value="client-id") \
                as publisher, patch.object(deploy, "ensure_graph_models"), \
                patch.object(deploy, "ensure_graph_object"), contextlib.redirect_stdout(io.StringIO()):
            deploy.deploy("new-rg")
        az.assert_any_call("group", "create", "--name", "new-rg",
                           "--location", "swedencentral")
        self.assertIn("location=swedencentral", az.call_args.args)
        publisher.assert_called_once_with("new-rg", "/storage/id", "example", 123456, "/graph/id")
        ensure_source.assert_called_once_with("https://search", "/storage/id")
        ensure_base.assert_called_once_with("https://search")
        ensure_toolbox.assert_called_once_with("new-rg", "foundry", "brain")

    @patch.object(deploy, "ensure_base")
    @patch.object(deploy, "ensure_source")
    @patch.object(deploy, "ensure_github_toolbox", return_value=("https://toolbox", "connection"))
    @patch.object(deploy, "az")
    def test_existing_group_uses_its_location(self, az, ensure_toolbox, ensure_source, ensure_base):
        outputs = {
            name: {"value": value}
            for name, value in {
                "storageId": "/storage/id", "storageName": "storage",
                "graphStorageId": "/graph/id", "graphStorageName": "graphstorage",
                "containerName": deploy.CONTAINER_NAME, "searchEndpoint": "https://search",
                "foundryName": "foundry", "projectName": "brain",
            }.items()
        }
        az.side_effect = [
            {"user": {"type": "user"}, "name": "sub", "id": "sub-id",
             "tenantId": "tenant-id"},
            "principal-id",
            True,
            "westeurope",
            {"properties": {"outputs": outputs}},
        ]
        with patch.object(deploy, "github_owner", return_value="example"), \
                patch.object(deploy, "github_owner_identity", return_value=("example", 123456)), \
                patch.object(deploy, "ensure_github_publisher", return_value="client-id"), \
                patch.object(deploy, "ensure_graph_models"), \
                patch.object(deploy, "ensure_graph_object"), \
                contextlib.redirect_stdout(io.StringIO()):
            deploy.deploy("existing-rg")
        self.assertIn("location=westeurope", az.call_args.args)
        self.assertFalse(any(call.args[:2] == ("group", "create") for call in az.call_args_list))


if __name__ == "__main__":
    unittest.main()
