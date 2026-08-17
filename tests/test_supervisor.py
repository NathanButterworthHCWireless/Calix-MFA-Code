import logging
import os
import pathlib
import sys
import tempfile
import time
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import supervisor


class SupervisorTests(unittest.TestCase):
    def test_env_loader_preserves_inherited_values(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_file = pathlib.Path(temp_dir) / ".env"
            env_file.write_text(
                "# comment\nEXISTING=from-file\nNEW_VALUE=hello=world\n",
                encoding="utf-8",
            )
            env = {"EXISTING": "from-shell"}

            supervisor.load_env_file(env_file, env)

        self.assertEqual(env["EXISTING"], "from-shell")
        self.assertEqual(env["NEW_VALUE"], "hello=world")

    def test_ngrok_command_is_an_argument_list(self):
        env = {
            "PORT": "3000",
            "NGROK_DOMAIN": "example.ngrok-free.dev",
            "PATH": os.environ.get("PATH", ""),
        }

        result = supervisor.build_tunnel_command(
            env, find_executable=lambda _name, path=None: r"C:\tools\ngrok.exe"
        )

        self.assertEqual(
            result,
            (
                "ngrok tunnel",
                [
                    r"C:\tools\ngrok.exe",
                    "http",
                    "3000",
                    "--url=https://example.ngrok-free.dev",
                ],
            ),
        )

    def test_public_health_url_can_be_explicit(self):
        env = {
            "NGROK_DOMAIN": "ignored.example",
            "PUBLIC_HEALTH_URL": "https://status.example/healthz",
        }
        self.assertEqual(
            supervisor.normalize_public_health_url(env),
            "https://status.example/healthz",
        )

    def test_parse_port_rejects_out_of_range_values(self):
        with self.assertRaisesRegex(ValueError, "between 1 and 65535"):
            supervisor.parse_port({"PORT": "70000"})

    def test_managed_process_restarts_after_exit(self):
        logger = logging.getLogger("supervisor-test")
        logger.addHandler(logging.NullHandler())
        child = supervisor.ManagedProcess(
            "short-lived test child",
            [sys.executable, "-c", "raise SystemExit(7)"],
            os.environ,
            logger,
        )

        started = time.monotonic()
        child.ensure_running(started)
        first_process = child.process
        self.assertIsNotNone(first_process)
        first_process.wait(timeout=5)

        detected = time.monotonic()
        child.ensure_running(detected)
        self.assertIsNone(child.process)
        child.ensure_running(detected + 1.1)

        try:
            self.assertIsNotNone(child.process)
            self.assertNotEqual(child.process.pid, first_process.pid)
        finally:
            child.stop()

    def test_instance_lock_blocks_a_duplicate_watchdog(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = pathlib.Path(temp_dir) / "watchdog.lock"
            first = supervisor.InstanceLock(lock_path)
            second = supervisor.InstanceLock(lock_path)

            self.assertTrue(first.acquire())
            try:
                self.assertFalse(second.acquire())
            finally:
                first.release()

            self.assertTrue(second.acquire())
            second.release()


if __name__ == "__main__":
    unittest.main()
