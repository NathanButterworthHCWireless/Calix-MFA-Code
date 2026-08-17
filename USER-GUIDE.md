# calixcode — User Guide

**What it is:** a Slack slash command that gives you your current Calix login
code (the 6-digit two-factor code) without reaching for your phone.

**Who it's for:** anyone in the workspace who has been allowlisted to use it.

---

## 1. Using it (everyday use)

In any Slack channel or DM, type:

```
/calixcode
```

You get back, within a second or two:

```
🔒 Calix code: 481920
Valid for 17s. Don't share it.
```

Three things to know:

- **Only you see it.** The reply is *ephemeral* — it appears in your view of the
  channel and nobody else's. It isn't stored in Slack history.
- **It expires fast.** The "Valid for Ns" is a countdown. If it says 3s, wait a
  moment and run the command again rather than racing the clock.
- **It works anywhere in Slack** — channel, DM, thread. Where you type it
  doesn't matter, because nobody else sees the result anyway.

### If you get "You're not authorized to use this command"

Your Slack user ID isn't on the allowlist. Ask the administrator to add it to
`ALLOWED_USER_IDS`.

---

## 2. Ground rules

- **Never paste the code into a channel, ticket, or email.** It's a second
  factor. The whole point of the ephemeral reply is that the code doesn't end up
  written down anywhere.
- **Don't screenshot it.**
- If you think someone else has run the command as you, tell the administrator —
  the underlying TOTP secret should be rotated.

---

## 3. What's actually running (administrator section)

A watchdog keeps the waitress-hosted Flask app and its tunnel running on the
host machine. If either process exits or repeatedly fails a health check, the
watchdog relaunches it.

```
Slack  ──HTTPS──>  ngrok tunnel  ──>  127.0.0.1:3000  ──>  calixcode (Flask/waitress)
```

| Piece | Where |
|---|---|
| App code | `app.py` |
| Process watchdog | `supervisor.py` |
| Secrets & config | `.env` (never committed) |
| One-time setup | `install.bat` |
| Start it | `run.bat` (starts tunnel + server) |
| Host machine | the mini PC — see `SETUP-MINIPC.md` |
| Public URL | `https://your-reserved-domain.ngrok-free.dev/calixcode` |

### Endpoints

| Route | Method | Purpose |
|---|---|---|
| `/calixcode` | POST | The slash command. Slack calls this. |
| `/healthz` | GET | Returns `ok`. Use for monitoring. |
| `/` | GET | Human-readable "it's running" message. |

### Starting and stopping

Normal operation: double-click **`run.bat`** and leave the window open. Closing
the window stops the service. The batch launcher also restarts the watchdog if
the watchdog itself exits unexpectedly.

Manual start (server only, no tunnel):

```powershell
cd <project folder>
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:3000 app:app
```

### Configuration (`.env`)

| Variable | Required | Purpose |
|---|---|---|
| `CALIX_TOTP_SECRET` | yes | The base32 TOTP seed exported from 2Fast. |
| `SLACK_SIGNING_SECRET` | yes | From the Slack app's Basic Information page. Used to verify requests. |
| `ALLOWED_USER_IDS` | no | Comma-separated Slack user IDs. Blank = anyone in the workspace. |
| `CALIX_TOTP_DIGITS` | no | Defaults to 6. |
| `CALIX_TOTP_PERIOD` | no | Defaults to 30 seconds. |
| `PORT` | no | Defaults to 3000. |
| `NGROK_DOMAIN` / `NGROK_AUTHTOKEN` | no | Tunnel settings used by `run.bat`. |
| `PUBLIC_HEALTH_URL` | no | Overrides the public health probe URL; normally derived from `NGROK_DOMAIN`. |

The app reads `.env` itself at startup, so no separate environment step is
needed — but if `.env` is missing or `CALIX_TOTP_SECRET` is unset, the app
refuses to start.

### Security model

- Every request is HMAC-verified against the Slack signing secret; anything else
  gets a 401.
- Requests older than 5 minutes are rejected (replay protection).
- Responses are ephemeral, so codes are never persisted in Slack.
- Optional per-user allowlist.

**The tradeoff:** to generate codes server-side, the host must hold the TOTP
seed. Anyone who compromises this machine holds your second factor. Keep the
host locked down and treat it as a credential store.

---

## 4. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `dispatch_failed` or a timeout in Slack | Server or tunnel is down. Check `http://localhost:3000/healthz` on the host, then the public `/healthz`. |
| Server or tunnel keeps restarting | Open `logs\calixcode.log`; it contains exit codes, health failures, and recent child-process output. |
| Slack says the endpoint returned 401 | `SLACK_SIGNING_SECRET` doesn't match the Slack app. Re-copy it into `.env` and restart. |
| Code is rejected by Calix | Usually clock drift — TOTP is time-based. Run `w32tm /resync` on the host. |
| Code never matches 2Fast | Wrong seed, or non-default digits/period/algorithm. Compare against 2Fast's account details. |
| `ERR_NGROK_334` | ngrok is running somewhere else on the same free account. Only one session at a time. |
| `Fatal error in launcher: Unable to create process` | The `.venv` was copied between machines. Delete `.venv` and re-run `install.bat`. |
| Nothing happens after a reboot | `run.bat` isn't set to start automatically. See `SETUP-MINIPC.md` §5. |

**Live request inspector:** `http://localhost:4040` on the host shows every
request ngrok forwards — the fastest way to tell "Slack never reached us" from
"we returned an error".

---

## 5. Who to contact

Contact the repository maintainer or your internal administrator.
