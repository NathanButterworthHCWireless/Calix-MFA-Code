"""
calixcode — Slack slash command that returns your current Calix TOTP code.

Type `/calixcode` in any channel and you (and only you) get an ephemeral
reply containing the current 6-digit code plus the seconds until it rolls over.

Security model:
  - Every request is verified against Slack's signing secret (HMAC).
  - Requests older than 5 minutes are rejected (replay protection).
  - The reply is ephemeral: response_type="ephemeral" => only the caller sees it.
  - The TOTP secret never leaves this server.
"""

import hashlib
import hmac
import os
import time
from pathlib import Path

import pyotp
from flask import Flask, request, jsonify, abort


def load_env_file() -> None:
    """Load values from .env when the app starts without a pre-populated shell."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()

app = Flask(__name__)

# --- Config: read from environment, never hardcode secrets ------------------
# The base32 TOTP secret exported from 2Fast (e.g. "JBSWY3DPEHPK3PXP").
TOTP_SECRET = os.environ["CALIX_TOTP_SECRET"].replace(" ", "")
# Slack "Signing Secret" from your app's Basic Information page.
SLACK_SIGNING_SECRET = os.environ["SLACK_SIGNING_SECRET"].encode()
# Optional: restrict who can run the command (comma-separated Slack user IDs).
ALLOWED_USER_IDS = {
    u.strip() for u in os.environ.get("ALLOWED_USER_IDS", "").split(",") if u.strip()
}

# TOTP parameters — adjust if 2Fast shows non-default values for this account.
totp = pyotp.TOTP(
    TOTP_SECRET,
    digits=int(os.environ.get("CALIX_TOTP_DIGITS", "6")),
    interval=int(os.environ.get("CALIX_TOTP_PERIOD", "30")),
    digest=hashlib.sha1,  # SHA1 is the TOTP default; change only if 2Fast says so
)


def verify_slack_signature(req) -> bool:
    """Validate the X-Slack-Signature header per Slack's spec."""
    timestamp = req.headers.get("X-Slack-Request-Timestamp", "")
    signature = req.headers.get("X-Slack-Signature", "")
    if not timestamp or not signature:
        return False

    # Replay protection: reject requests older than 5 minutes.
    try:
        if abs(time.time() - int(timestamp)) > 60 * 5:
            return False
    except ValueError:
        return False

    basestring = f"v0:{timestamp}:{req.get_data(as_text=True)}".encode()
    expected = "v0=" + hmac.new(SLACK_SIGNING_SECRET, basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def current_code():
    """Return (code, seconds_left) for the Calix account.

    Single entry point for code generation so future consumers (e.g. an
    authenticated Bravardio /code endpoint) reuse the exact same path and the
    TOTP seed lives in exactly one place.
    """
    code = totp.now()
    seconds_left = totp.interval - (int(time.time()) % totp.interval)
    return code, seconds_left


@app.route("/", methods=["GET"])
def index():
    return "calixcode is running. Use POST /calixcode from Slack.", 200


@app.route("/calixcode", methods=["GET", "POST"])
def calixcode():
    if request.method == "GET":
        return "calixcode endpoint is ready. Slack should POST here.", 200

    if not verify_slack_signature(request):
        abort(401)

    user_id = request.form.get("user_id", "")
    if ALLOWED_USER_IDS and user_id not in ALLOWED_USER_IDS:
        return jsonify(
            response_type="ephemeral",
            text=":no_entry: You're not authorized to use this command.",
        )

    code, seconds_left = current_code()

    return jsonify(
        response_type="ephemeral",  # only the caller sees this
        text=(
            f":lock: *Calix code:* `{code}`\n"
            f"_Valid for {seconds_left}s. Don't share it._"
        ),
    )


@app.route("/healthz")
def healthz():
    return "ok", 200


if __name__ == "__main__":
    # Bind to localhost only; expose via a tunnel/reverse proxy that terminates TLS.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "3000")))
