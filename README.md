# calixcode — Slack `/calixcode` slash command

Type `/calixcode` in any Slack channel and get a private (ephemeral) reply with
your current Calix TOTP code and how many seconds it's valid for.

```
You typed:  /calixcode
You see:    🔒 Calix code: 481920
            Valid for 17s. Don't share it.
```

Nobody else in the channel sees it.

---

## ⚠️ Read this first — the security tradeoff

A TOTP code is your *second factor*. To generate it on a server, this app must
store the underlying **TOTP secret (seed)**. That means: anyone who can breach
this host, read its environment, or trigger the command as you, effectively
holds your second factor. Mitigations baked in:

- Slack request signature verification (rejects anything not from Slack).
- 5-minute replay window.
- Optional allowlist of Slack user IDs.
- Ephemeral responses (the code is never posted publicly or stored in Slack).

For a personal/internal convenience tool this is usually an acceptable tradeoff
— but go in with eyes open, keep the host locked down, and read the
[security policy](SECURITY.md) before publishing or reporting a problem.

---

## Step 1 — Get the TOTP secret out of 2Fast

2Fast stores the secret encrypted; you need to surface the raw base32 seed.

1. Open **2Fast** and unlock it.
2. Click the **Calix** account entry to open its details.
3. Look for **Edit** / the **⋮ (more)** menu / a **QR code** or **Show secret**
   option. 2Fast can display the account's QR code and/or secret key.
4. Grab **one** of these:
   - the **secret key** — a string of A–Z and 2–7 (base32), e.g. `JBSWY3DPEHPK3PXP`, **or**
   - the **QR code**, which encodes an `otpauth://` URI like:
     `otpauth://totp/Calix:you?secret=JBSWY3DPEHPK3PXP&issuer=Calix&digits=6&period=30&algorithm=SHA1`
5. From the QR/URI, the part after `secret=` is what goes into `CALIX_TOTP_SECRET`.
   Also note `digits`, `period`, and `algorithm` if they aren't the defaults
   (6 / 30 / SHA1) — set the matching env vars if so.

> If 2Fast won't show the secret directly, use its **Export / Backup** feature.
> The original QR code or setup key from when you enrolled Calix also works.

**Verify before wiring up Slack** (see Step 4) — confirm the code this app
generates matches what 2Fast shows at the same moment.

## Step 2 — Create the Slack app

1. Go to <https://api.slack.com/apps> → **Create New App** → **From scratch**.
2. Name it (e.g. "Calix Code"), pick your workspace.
3. **Slash Commands** → **Create New Command**:
   - Command: `/calixcode`
   - Request URL: `https://YOUR_PUBLIC_URL/calixcode` (from Step 5)
   - Short description: "Get my current Calix login code"
4. **Basic Information** → copy the **Signing Secret** → into `SLACK_SIGNING_SECRET`.
5. **Install App** → **Install to Workspace**.

## Step 3 — Configure

```powershell
cd C:\path\to\calixcode-slack
copy .env.example .env
# edit .env with your real secret + signing secret
```

## Step 4 — Install & run (Windows)

Python 3.10 or newer is required; Python 3.12 is the recommended deployment
version.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# start the watchdog; it loads .env and keeps Waitress and the tunnel running
.\run.ps1
```

Quick local sanity check of the TOTP value:

```powershell
python -c "import app; print(app.current_code()[0])"
```

Compare that number to what 2Fast shows right now — they should match.

## Step 5 — Expose it over HTTPS

Slack needs a public HTTPS URL. The watchdog automatically starts ngrok when
`NGROK_DOMAIN` is set, or a named Cloudflare tunnel when
`CLOUDFLARE_TUNNEL_TOKEN` is set. Configure one of those options in `.env`.

For a temporary Cloudflare quick tunnel, leave both settings blank, start the
watchdog, and run this separately:

```powershell
# install cloudflared, then:
cloudflared tunnel --url http://127.0.0.1:3000
```

It prints a `https://<random>.trycloudflare.com` URL. Put `<that-url>/calixcode`
into the slash command's **Request URL** (Step 2.3). For a stable URL, set up a
named tunnel bound to a domain you control. `ngrok http 3000` works too.

## Step 6 — Test

In Slack, type `/calixcode`. You should get the ephemeral code reply within a
couple seconds. (Slack requires a response within 3 seconds — this app replies
immediately, so you're fine.)

---

## Troubleshooting

- **"dispatch_failed" / timeout in Slack** — your public URL isn't reachable or
  the server isn't running. Check the tunnel and `GET /healthz`.
- **401 from the app** — signing secret mismatch, or the request wasn't from
  Slack. Re-copy `SLACK_SIGNING_SECRET`.
- **Code doesn't match 2Fast** — wrong secret, or non-default digits/period/algo.
  Set `CALIX_TOTP_DIGITS` / `CALIX_TOTP_PERIOD` and the digest in `app.py`.
- **Clock skew** — TOTP depends on system time. Make sure the host clock is
  synced (Windows: `w32tm /resync`).
- **Server or tunnel exits** — the watchdog restarts it automatically. Its
  current and recent history is in `logs\calixcode.log`.
- **It immediately says it is already running** — another watchdog owns the
  app. This prevents two ngrok sessions from fighting over the reserved domain.

## Development

Tests use fixed dummy credentials and never require the local `.env` file:

```powershell
python -m unittest discover -s tests -v
```

GitHub Actions runs the same suite on Windows with Python 3.12. Runtime files,
virtual environments, logs, caches, and all `.env` variants except
`.env.example` are excluded from Git.
