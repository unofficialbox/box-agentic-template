import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import connections


class ConnectionTests(unittest.TestCase):
    def test_list_strips_secrets_and_classifies_sessions(self):
        payload = {
            "result": {
                "nonScratchOrgs": [{
                    "alias": "ready",
                    "username": "person@example.com",
                    "orgId": "00Dsecret",
                    "accessToken": "token-value",
                    "connectedStatus": "Connected",
                    "instanceUrl": "https://example.my.salesforce.com",
                    "isDefaultUsername": True,
                }],
                "devHubs": [{
                    "alias": "old-hub",
                    "accessToken": "another-token",
                    "connectedStatus": "Unable to refresh session: expired access/refresh token",
                    "instanceUrl": "https://hub.my.salesforce.com",
                }],
            }
        }

        def run(args):
            if args[0] == "sf":
                return 0, json.dumps(payload), ""
            return 1, "", "Authentication failed: token is invalid or expired. access_token=should-not-leak"

        listed = connections.list_connections(run)
        encoded = json.dumps(listed)
        self.assertNotIn("token-value", encoded)
        self.assertNotIn("another-token", encoded)
        self.assertNotIn("person@example.com", encoded)
        self.assertNotIn("00Dsecret", encoded)
        self.assertNotIn("should-not-leak", encoded)
        self.assertEqual(listed["salesforce"]["sessions"][0]["alias"], "ready")
        self.assertEqual(listed["salesforce"]["sessions"][0]["status"], "connected")
        self.assertEqual(listed["salesforce"]["sessions"][1]["status"], "expired")
        self.assertEqual(listed["box"]["status"], "expired")
        self.assertEqual(listed["box"]["authorize"], ["box", "login", "--reauthorize"])
        oauth = connections.box_session(1, "", 'Can\'t load the default OAuth environment. Please reauthorize.')
        self.assertEqual(oauth["status"], "expired")
        self.assertEqual(oauth["authorize"], ["box", "login", "--reauthorize"])
        self.assertTrue(listed["selection_required"])

    def test_box_connected_keeps_name_and_drops_ids(self):
        def run(args):
            if args[0] == "sf":
                return 0, "{}", ""
            return 0, json.dumps({"id": "123", "name": "Demo user", "login": "person@example.com", "enterprise": {"id": "ent", "name": "Demo enterprise"}}), ""

        listed = connections.list_connections(run)
        self.assertEqual(listed["salesforce"]["sessions"], [])
        self.assertEqual(listed["box"]["status"], "connected")
        self.assertEqual(listed["box"]["name"], "Demo user")
        self.assertEqual(listed["box"]["enterprise"], "Demo enterprise")
        self.assertNotIn("person@example.com", json.dumps(listed))
        self.assertNotIn("123", json.dumps(listed["box"]))

    def test_missing_clis_do_not_invent_a_session(self):
        def run(args):
            raise FileNotFoundError("No such file or directory: " + args[0])

        listed = connections.list_connections(run)
        self.assertEqual(listed["salesforce"]["status"], "unavailable")
        self.assertEqual(listed["salesforce"]["sessions"], [])
        self.assertEqual(listed["box"]["status"], "missing")
        self.assertEqual(listed["box"]["authorize"], ["box", "login"])

    def test_authorize_commands_match_the_selected_platform(self):
        self.assertEqual(connections.authorize_command("salesforce", alias="kadams"), ["sf", "org", "login", "web", "--alias", "kadams"])
        self.assertEqual(connections.authorize_command("box", reauthorize=True), ["box", "login", "--reauthorize"])
        self.assertEqual(connections.authorize_command("box"), ["box", "login"])
        with self.assertRaises(ValueError):
            connections.authorize_command("salesforce", alias="has space")
        with self.assertRaises(ValueError):
            connections.authorize_command("other")

    def test_cli_list_prints_redacted_json(self):
        def run(args):
            if args[0] == "sf":
                return 1, "", "access_token=hidden org request failed"
            return 0, "not-json", ""

        with redirect_stdout(io.StringIO()):
            self.assertEqual(connections.main(["list"], run=run), 0)
        listed = connections.list_connections(run)
        self.assertEqual(listed["salesforce"]["status"], "unavailable")
        self.assertNotIn("hidden", listed["salesforce"]["detail"])
        self.assertEqual(listed["box"]["status"], "connected")

    def test_cli_list_uses_the_read_only_path(self):
        result = subprocess.run([sys.executable, "scripts/connections.py", "authorize", "--platform", "salesforce"], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("alias", result.stderr)
        self.assertNotIn("accessToken", result.stderr)
