import importlib.util
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# CI and local tests must never depend on or load the real credential file.
os.environ["CALIX_TOTP_SECRET"] = "JBSWY3DPEHPK3PXP"
os.environ["SLACK_SIGNING_SECRET"] = "test-signing-secret"
os.environ["ALLOWED_USER_IDS"] = ""
os.environ["CALIX_TOTP_DIGITS"] = "6"
os.environ["CALIX_TOTP_PERIOD"] = "30"

spec = importlib.util.spec_from_file_location("app_module", ROOT / "app.py")
app_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app_module)


class AppTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_root_is_healthy(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"calixcode", response.data)

    def test_healthz(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"ok")

    def test_calixcode_get_is_ok(self):
        response = self.client.get("/calixcode")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Slack", response.data)

    def test_calixcode_requires_slack_signature(self):
        response = self.client.post(
            "/calixcode",
            data={"user_id": "U123", "text": ""},
            headers={"X-Slack-Signature": "v0=bad", "X-Slack-Request-Timestamp": "1"},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
