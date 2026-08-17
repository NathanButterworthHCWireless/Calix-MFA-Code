# Moving calixcode to the mini PC

## 1. Transfer the folder

Clone the repository on the mini PC, or copy the source folder using your
approved file-transfer method.

**Skip / delete the `.venv` folder** — it's tied to this machine and won't work
on the other one. `install.bat` rebuilds it fresh. (If you already copied it,
just delete `.venv` on the mini PC before installing.)

Create `.env` from `.env.example` on the mini PC and enter the credentials
there. If an existing `.env` must be transferred, send it separately over an
approved secure channel; never add it to Git or a repository archive.

## 2. Install (once)

On the mini PC, double-click **`install.bat`**.

- If it says Python isn't installed, install it first
  (`winget install -e --id Python.Python.3.12`, ticking "Add to PATH"),
  then run `install.bat` again.
- It creates the venv, installs dependencies, and checks `.env` exists.

## 3. Set up ngrok on this PC

calixcode uses **ngrok**, bound to your reserved domain so the public URL is
stable.

1. Install ngrok: `winget install -e --id ngrok.ngrok`
2. Put your ngrok **authtoken** into `NGROK_AUTHTOKEN=` in `.env`
   (from https://dashboard.ngrok.com -> Your Authtoken). `install.bat` will
   configure ngrok with it automatically. (Or run
   `ngrok config add-authtoken YOUR_TOKEN` once yourself and leave it blank.)
3. `NGROK_DOMAIN` is already set in `.env` to your reserved domain — `run.bat`
   starts ngrok bound to it.

**Important — one ngrok session per free account.** Make sure ngrok is **not**
running anywhere else (e.g. your old machine) while it runs here, or you'll get
`ERR_NGROK_334`.

## 4. Run

Double-click **`run.bat`**. It starts a watchdog that loads `.env`, starts ngrok
and the server, checks both health endpoints, and relaunches either process if
it fails. Leave the watchdog window open.

Then set the Slack slash command's **Request URL** (once) to:
```
https://your-reserved-domain.ngrok-free.dev/calixcode
```

Test by typing `/calixcode` in Slack.

## 5. (Optional) Start automatically on boot

For true set-and-forget on a mini PC that should always be up:

- Put a shortcut to `run.bat` in the Startup folder
  (`shell:startup`), **or**
- Better: register the server with Windows Task Scheduler so it runs at boot
  whether or not anyone is logged in.

## Health check

- Server up locally?  open `http://localhost:3000/healthz` → should say `ok`
- Tunnel reaching it? Open `https://your-reserved-domain.ngrok-free.dev/healthz` → `ok`
- ngrok inspector (live requests): `http://localhost:4040`
- Restart history and errors: `logs\calixcode.log`
- Wrong codes?  check the mini PC's clock is synced (TOTP is time-based):
  `w32tm /resync`
