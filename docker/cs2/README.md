cs2-dash on the NUC. App source and plan: desktop ~/Projects/cs2-dash (docs/architecture.md).
- ~/docker/cs2: compose.yaml + .env (token, ntfy topic; chmod 600)
- /srv/cs2dash/{src,data,inbox}: build checkout, SQLite DB, demo inbox (owned by user, container runs as 1000)
- nginx conf.d/cs2.conf (copy here as cs2.conf)
- Grafana: frser-sqlite-datasource plugin, /srv/cs2dash/data mounted :ro at /cs2dash
Update: rsync repo to /srv/cs2dash/src, then `docker compose up -d --build`.
