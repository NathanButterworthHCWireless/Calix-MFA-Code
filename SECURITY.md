# Security policy

## Protect credentials

This application handles a TOTP seed and a Slack signing secret. Never include
real values in an issue, pull request, screenshot, log excerpt, or commit. Keep
them only in the ignored `.env` file or an appropriate secret manager.

If a real TOTP seed, Slack signing secret, ngrok token, or tunnel token is ever
committed, treat it as compromised. Revoke or rotate it immediately; deleting
it in a later commit does not remove it from Git history.

## Reporting a vulnerability

Report vulnerabilities privately to the repository maintainer. Include clear
reproduction steps, affected versions or commits, and the expected impact, but
do not include live credentials or one-time codes.
