"""Keep the calixcode web server and its public tunnel running.

This process is intentionally dependency-free so it can supervise the virtual
environment even when one of the application dependencies is what failed.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import Callable, Mapping, Sequence
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parent
LOG_PATH = ROOT / "logs" / "calixcode.log"
LOCK_PATH = ROOT / ".calixcode-supervisor.lock"

LOCAL_HEALTH_INTERVAL = 10.0
PUBLIC_HEALTH_INTERVAL = 30.0
HEALTH_FAILURE_LIMIT = 3
STARTUP_GRACE = 10.0
STABLE_UPTIME = 60.0
MAX_RESTART_DELAY = 60.0
ALREADY_RUNNING_EXIT_CODE = 10


def load_env_file(path: Path, environ: dict[str, str] | None = None) -> None:
    """Load simple KEY=VALUE entries without replacing inherited values."""
    target = os.environ if environ is None else environ
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        target.setdefault(key.strip(), value.strip())


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("calixcode.supervisor")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        logfile = RotatingFileHandler(
            LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        logfile.setFormatter(formatter)
        logger.addHandler(logfile)
    except OSError as exc:
        logger.warning("Could not open %s: %s", LOG_PATH, exc)

    return logger


class InstanceLock:
    """An OS-owned lock that is automatically released after a crash."""

    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def acquire(self) -> bool:
        try:
            self.handle = self.path.open("a+b")
            if self.path.stat().st_size == 0:
                self.handle.write(b"1")
                self.handle.flush()
            self.handle.seek(0)

            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if self.handle is not None:
                self.handle.close()
            self.handle = None
            return False
        return True

    def release(self) -> None:
        if self.handle is None:
            return
        try:
            try:
                self.handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        finally:
            self.handle.close()
            self.handle = None


class ManagedProcess:
    """A child process that restarts with bounded exponential backoff."""

    def __init__(
        self,
        name: str,
        command: Sequence[str],
        env: Mapping[str, str],
        logger: logging.Logger,
        popen: Callable[..., subprocess.Popen[str]] = subprocess.Popen,
    ):
        self.name = name
        self.command = list(command)
        self.env = dict(env)
        self.logger = logger
        self.popen = popen
        self.process: subprocess.Popen[str] | None = None
        self.started_at = 0.0
        self.next_start = 0.0
        self.restart_delay = 1.0

    @property
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    @property
    def uptime(self) -> float:
        return time.monotonic() - self.started_at if self.is_running else 0.0

    def ensure_running(self, now: float) -> None:
        if self.process is not None:
            return_code = self.process.poll()
            if return_code is None:
                return

            uptime = max(0.0, now - self.started_at)
            if uptime >= STABLE_UPTIME:
                self.restart_delay = 1.0
            delay = self.restart_delay
            self.restart_delay = min(self.restart_delay * 2, MAX_RESTART_DELAY)
            self.process = None
            self.next_start = now + delay
            self.logger.warning(
                "%s exited with code %s after %.1fs; restarting in %.0fs",
                self.name,
                return_code,
                uptime,
                delay,
            )

        if now < self.next_start:
            return

        creation_flags = 0
        if os.name == "nt":
            creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP

        try:
            self.process = self.popen(
                self.command,
                cwd=ROOT,
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creation_flags,
            )
        except OSError as exc:
            delay = self.restart_delay
            self.restart_delay = min(self.restart_delay * 2, MAX_RESTART_DELAY)
            self.next_start = now + delay
            self.logger.error(
                "Could not start %s: %s; retrying in %.0fs", self.name, exc, delay
            )
            return

        self.started_at = now
        self.logger.info("Started %s (PID %s)", self.name, self.process.pid)
        if self.process.stdout is not None:
            threading.Thread(
                target=self._relay_output,
                args=(self.process, self.process.stdout),
                name=f"{self.name}-output",
                daemon=True,
            ).start()

    def _relay_output(self, process: subprocess.Popen[str], stream) -> None:
        try:
            for line in stream:
                message = line.rstrip()
                if message:
                    self.logger.info("[%s] %s", self.name, message)
        except (OSError, ValueError):
            pass
        finally:
            stream.close()

    def restart(self, reason: str) -> None:
        self.logger.warning("Restarting %s: %s", self.name, reason)
        self.stop()
        self.restart_delay = 1.0
        self.next_start = time.monotonic() + 1.0

    def stop(self) -> None:
        process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return

        self.logger.info("Stopping %s (PID %s)", self.name, process.pid)
        try:
            process.terminate()
        except OSError:
            return
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.logger.warning("%s did not stop promptly; killing it", self.name)
            try:
                process.kill()
                process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired) as exc:
                self.logger.error("Could not stop %s cleanly: %s", self.name, exc)


def normalize_public_health_url(env: Mapping[str, str]) -> str | None:
    explicit = env.get("PUBLIC_HEALTH_URL", "").strip()
    if explicit:
        return explicit

    domain = env.get("NGROK_DOMAIN", "").strip().rstrip("/")
    if not domain:
        return None
    if not domain.startswith(("http://", "https://")):
        domain = f"https://{domain}"
    return f"{domain}/healthz"


def build_tunnel_command(
    env: Mapping[str, str], find_executable: Callable[..., str | None] = shutil.which
) -> tuple[str, list[str]] | None:
    path = env.get("PATH")
    domain = env.get("NGROK_DOMAIN", "").strip()
    if domain:
        executable = find_executable("ngrok", path=path)
        if executable:
            if not domain.startswith(("http://", "https://")):
                domain = f"https://{domain}"
            return "ngrok tunnel", [executable, "http", env["PORT"], f"--url={domain}"]
        return None

    token = env.get("CLOUDFLARE_TUNNEL_TOKEN", "").strip()
    if token:
        executable = find_executable("cloudflared", path=path)
        if executable:
            return "Cloudflare tunnel", [executable, "tunnel", "run", "--token", token]
    return None


def check_health(url: str, timeout: float = 5.0) -> tuple[bool, str]:
    """Check a health endpoint without honoring proxy variables for localhost."""
    request = Request(
        url,
        headers={
            "User-Agent": "calixcode-watchdog/1.0",
            "ngrok-skip-browser-warning": "true",
        },
    )
    opener = (
        build_opener(ProxyHandler({}))
        if url.startswith("http://127.0.0.1")
        else build_opener()
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(64).strip()
            if response.status == 200 and body == b"ok":
                return True, "ok"
            return False, f"HTTP {response.status}, body={body[:40]!r}"
    except (OSError, URLError, ValueError) as exc:
        return False, str(exc)


def parse_port(env: dict[str, str]) -> int:
    raw_port = env.get("PORT", "3000").strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f"PORT must be a number, got {raw_port!r}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"PORT must be between 1 and 65535, got {port}")
    env["PORT"] = str(port)
    return port


def run() -> int:
    load_env_file(ROOT / ".env")
    logger = configure_logging()
    lock = InstanceLock(LOCK_PATH)
    try:
        acquired = lock.acquire()
    except OSError as exc:
        logger.error("Could not create the watchdog lock at %s: %s", LOCK_PATH, exc)
        return 1
    if not acquired:
        logger.error("calixcode is already supervised by another process")
        return ALREADY_RUNNING_EXIT_CODE

    children: list[ManagedProcess] = []
    stop_requested = threading.Event()

    def request_stop(signum, _frame) -> None:
        logger.info("Received signal %s; shutting down", signum)
        stop_requested.set()

    try:
        for required in ("CALIX_TOTP_SECRET", "SLACK_SIGNING_SECRET"):
            if not os.environ.get(required, "").strip():
                logger.error("%s is missing from .env", required)
                return 2

        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        port = parse_port(env)

        server = ManagedProcess(
            "calixcode server",
            [
                sys.executable,
                "-m",
                "waitress",
                f"--listen=127.0.0.1:{port}",
                "app:app",
            ],
            env,
            logger,
        )
        children.append(server)

        tunnel_details = build_tunnel_command(env)
        tunnel = None
        if tunnel_details is not None:
            tunnel_name, tunnel_command = tunnel_details
            tunnel = ManagedProcess(tunnel_name, tunnel_command, env, logger)
            children.append(tunnel)
        elif env.get("NGROK_DOMAIN", "").strip():
            logger.error("NGROK_DOMAIN is configured, but ngrok was not found on PATH")
        elif env.get("CLOUDFLARE_TUNNEL_TOKEN", "").strip():
            logger.error(
                "A Cloudflare tunnel is configured, but cloudflared was not found on PATH"
            )
        else:
            logger.warning("No public tunnel is configured; only the local server will run")

        public_health_url = normalize_public_health_url(env) if tunnel else None
        local_health_url = f"http://127.0.0.1:{port}/healthz"
        logger.info("Watchdog started; logs are in %s", LOG_PATH)
        logger.info("Local health check: %s", local_health_url)
        if public_health_url:
            logger.info("Public health check: %s", public_health_url)

        signal.signal(signal.SIGINT, request_stop)
        signal.signal(signal.SIGTERM, request_stop)

        local_failures = 0
        public_failures = 0
        next_local_check = 0.0
        next_public_check = 0.0

        while not stop_requested.is_set():
            now = time.monotonic()
            for child in children:
                child.ensure_running(now)

            if (
                server.is_running
                and server.uptime >= STARTUP_GRACE
                and now >= next_local_check
            ):
                healthy, detail = check_health(local_health_url)
                next_local_check = now + LOCAL_HEALTH_INTERVAL
                if healthy:
                    if local_failures:
                        logger.info("Local health check recovered")
                    local_failures = 0
                else:
                    local_failures += 1
                    logger.warning(
                        "Local health check failed (%s/%s): %s",
                        local_failures,
                        HEALTH_FAILURE_LIMIT,
                        detail,
                    )
                    if local_failures >= HEALTH_FAILURE_LIMIT:
                        server.restart("local health check failed repeatedly")
                        local_failures = 0

            if (
                tunnel is not None
                and public_health_url
                and tunnel.is_running
                and tunnel.uptime >= STARTUP_GRACE
                and server.is_running
                and local_failures == 0
                and now >= next_public_check
            ):
                healthy, detail = check_health(public_health_url, timeout=10.0)
                next_public_check = now + PUBLIC_HEALTH_INTERVAL
                if healthy:
                    if public_failures:
                        logger.info("Public health check recovered")
                    public_failures = 0
                else:
                    public_failures += 1
                    logger.warning(
                        "Public health check failed (%s/%s): %s",
                        public_failures,
                        HEALTH_FAILURE_LIMIT,
                        detail,
                    )
                    if public_failures >= HEALTH_FAILURE_LIMIT:
                        tunnel.restart("public health check failed repeatedly")
                        public_failures = 0

            stop_requested.wait(1.0)

        return 0
    except ValueError as exc:
        logger.error("Configuration error: %s", exc)
        return 2
    except Exception:
        logger.exception("The watchdog hit an unexpected error")
        return 1
    finally:
        for child in reversed(children):
            child.stop()
        lock.release()
        logger.info("Watchdog stopped")


if __name__ == "__main__":
    raise SystemExit(run())
