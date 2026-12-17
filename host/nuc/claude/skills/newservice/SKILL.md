---
name: newservice
description: Add a new self-hosted service to the homelab (compose dir, nginx *.lab vhost, Authentik provider, Kuma monitor, dash tile, docs row). Use when the user wants a new app installed on the NUC.
disable-model-invocation: true
---
Confirm name, subdomain `<name>.lab` and RAM estimate with the user first. Then:
1. `~/docker/<name>/compose.yaml`: pinned image tag, `restart: unless-stopped`, log size caps, bind to 127.0.0.1, `.env` for secrets (chmod 600, never printed), no new ports on 0.0.0.0.
2. nginx vhost in ~/docker/nginx/conf.d/<name>.conf like its siblings (local-CA TLS; add the name to ~/ca/names.txt and reissue only if the cert lacks it), behind Authentik forward-auth unless the app has its own SSO. `nginx -t` before reload. `*.lab` already resolves; do not touch Pi-hole.
3. Authentik: provider + application + outpost binding (see docs/homenuc.md).
4. Uptime Kuma monitor with ntfy on failure; dash tile in ~/docker/dash/config.json.
5. Backups: add the data dir to the restic job if it holds state.
6. Security review of the new exposure (run /security-review if code was written): tailnet only, nothing reachable from the internet.
7. Test with curl via nginx and a headless check, add the docs row in docs/homenuc.md and setup-docs, commit as <user> (no trailer), push.
Back up every live file before editing (`.bak-YYYY-MM-DD`).
