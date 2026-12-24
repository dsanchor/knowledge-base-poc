import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "configure_repo", Path(__file__).with_name("configure-repo.py")
)
configure_repo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(configure_repo)


class ConfigureRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.client_id = "11111111-1111-1111-1111-111111111111"
        self.variables = {}

    def az(self, *args):
        if args[:2] == ("account", "show"):
            return {"tenantId": "tenant", "id": "subscription"}
        if args[:3] == ("storage", "account", "list"):
            return [{"name": "stbrain123"}, {"name": "stgraph123"}]
        if args[:3] == ("ad", "sp", "show"):
            return {"appId": self.client_id}
        raise AssertionError(args)

    def github(self, *args):
        if args[:2] == ("repo", "view"):
            return json.dumps({"nameWithOwner": "owner/repo"})
        if args[:2] == ("variable", "list"):
            return json.dumps([
                {"name": name, "value": value}
                for name, value in self.variables.items()
            ])
        if args[:2] == ("variable", "set"):
            self.variables[args[2]] = args[args.index("--body") + 1]
            return ""
        raise AssertionError(args)

    def test_resource_group_is_required_and_passed_to_configuration(self):
        for args in (["configure-repo.py", "owner/repo"],
                     ["configure-repo.py", "owner/repo", "--resource-group", ""]):
            with self.subTest(args=args), patch.object(sys, "argv", args), \
                    patch.object(configure_repo, "configure") as configure, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    configure_repo.main()
                self.assertEqual(exc.exception.code, 2)
                configure.assert_not_called()
        with patch.object(sys, "argv", [
            "configure-repo.py", "owner/repo", "--resource-group", "my-rg"
        ]), patch.object(configure_repo, "configure") as configure:
            self.assertEqual(configure_repo.main(), 0)
            configure.assert_called_once_with("owner/repo", "my-rg", None, None, False, None)

    def test_configures_and_repeats_without_rewriting(self):
        with patch.object(configure_repo, "az", side_effect=self.az), \
                patch.object(configure_repo, "github", side_effect=self.github) as github, \
                contextlib.redirect_stdout(io.StringIO()):
            configure_repo.configure("owner/repo", "rg", "stbrain123", self.client_id, False)
            self.assertEqual(self.variables, {
                "BRAIN_AZURE_CLIENT_ID": self.client_id,
                "BRAIN_AZURE_TENANT_ID": "tenant",
                "BRAIN_AZURE_SUBSCRIPTION_ID": "subscription",
                "BRAIN_STORAGE_ACCOUNT_NAME": "stbrain123",
                "BRAIN_GRAPH_STORAGE_ACCOUNT_NAME": "stgraph123",
            })
            configure_repo.configure("owner/repo", "rg", "stbrain123", self.client_id, False)
        writes = [call for call in github.call_args_list if call.args[:2] == ("variable", "set")]
        self.assertEqual(len(writes), 5)

    def test_conflict_requires_explicit_overwrite_before_any_write(self):
        self.variables["BRAIN_STORAGE_ACCOUNT_NAME"] = "other"
        with patch.object(configure_repo, "az", side_effect=self.az), \
                patch.object(configure_repo, "github", side_effect=self.github) as github:
            with self.assertRaisesRegex(configure_repo.DeploymentError, "--overwrite"):
                configure_repo.configure("owner/repo", "rg", "stbrain123", self.client_id, False)
        self.assertFalse(any(call.args[:2] == ("variable", "set")
                             for call in github.call_args_list))

    def test_overwrite_updates_only_changed_variables(self):
        self.variables = {
            "BRAIN_AZURE_CLIENT_ID": self.client_id,
            "BRAIN_AZURE_TENANT_ID": "tenant",
            "BRAIN_AZURE_SUBSCRIPTION_ID": "subscription",
            "BRAIN_STORAGE_ACCOUNT_NAME": "other",
            "BRAIN_GRAPH_STORAGE_ACCOUNT_NAME": "stgraph123",
        }
        with patch.object(configure_repo, "az", side_effect=self.az), \
                patch.object(configure_repo, "github", side_effect=self.github) as github, \
                contextlib.redirect_stdout(io.StringIO()):
            configure_repo.configure("owner/repo", "rg", "stbrain123", self.client_id, True)
        writes = [call for call in github.call_args_list if call.args[:2] == ("variable", "set")]
        self.assertEqual(len(writes), 1)
        self.assertEqual(self.variables["BRAIN_STORAGE_ACCOUNT_NAME"], "stbrain123")

    def test_verification_failure_is_reported(self):
        def ignored_writes(*args):
            if args[:2] == ("variable", "set"):
                return ""
            return self.github(*args)

        with patch.object(configure_repo, "az", side_effect=self.az), \
                patch.object(configure_repo, "github", side_effect=ignored_writes):
            with self.assertRaisesRegex(configure_repo.DeploymentError, "No se pudieron verificar"):
                configure_repo.configure("owner/repo", "rg", "stbrain123", self.client_id, False)

    def test_storage_discovery_rejects_ambiguity(self):
        with patch.object(configure_repo, "az", return_value=[
            {"name": "first"}, {"name": "second"}
        ]):
            with self.assertRaisesRegex(configure_repo.DeploymentError, "--storage-account"):
                configure_repo.choose_storage("rg", None)
            self.assertEqual(configure_repo.choose_storage("rg", "second"), "second")

    def test_application_discovery_rejects_ambiguity(self):
        applications = [
            {"displayName": "brain-github-publisher-storage", "appId": self.client_id},
            {"displayName": "brain-github-publisher-storage", "appId": self.client_id},
        ]
        with patch.object(configure_repo, "az", return_value=applications):
            with self.assertRaisesRegex(configure_repo.DeploymentError, "--app-id"):
                configure_repo.choose_application("storage", None)

    def test_automatic_application_discovery_checks_service_principal(self):
        with patch.object(configure_repo, "az", side_effect=[
            [{"displayName": "brain-github-publisher-storage", "appId": self.client_id}],
            {"appId": self.client_id},
        ]):
            self.assertEqual(configure_repo.choose_application("storage", None), self.client_id)

    def test_missing_service_principal_is_an_error(self):
        with patch.object(configure_repo, "az", return_value={}):
            with self.assertRaisesRegex(configure_repo.DeploymentError, "service principal"):
                configure_repo.choose_application("storage", self.client_id)


if __name__ == "__main__":
    unittest.main()
