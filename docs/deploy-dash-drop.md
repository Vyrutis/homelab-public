# Deploy: Drop + new dash panel (2026-12-14)

Everything is in the repo. Run it from the desktop (CachyOS), in the repo checkout, with SSH access to the NUC:

```bash
git pull                        # or copy the repo over
bash host/desktop/deploy-dash-drop
# other address (e.g. Tailscale):  NUC=user@100.x.y.z bash host/desktop/deploy-dash-drop
```

The script asks before each stage and is safe to re-run (dated backups, existing `.env` kept, nothing deleted):
1. Backs up on the NUC: `~/docker/dash.bak-DATE`, `drop.conf`, the Authentik `lab.yaml`, `/usr/local/bin/homenuc-backup`.
2. Shows what differs between the NUC's dash and the repo (the notes say v3 was uncommitted on the NUC), then asks before overwriting.
3. Copies `docker/drop`, `docker/dash`, `docker/nginx/conf.d/drop.conf`, the Authentik blueprint and the backup script (adds `/srv/drop`).
4. On the NUC: creates `/srv/drop`, generates `drop/.env` tokens (only if missing), starts Drop, copies the `dash` token into `~/docker/dash/.env` as `DROP_TOKEN`, adds `drop` to `~/ca/names.txt` and reissues the certificate, runs `nginx -t`, reloads nginx, recreates dash, then checks `/health`, `/api/summary` and `/api/drop`.

## After the script (by hand)
- **Authentik:** the blueprint creates the Drop app and provider and adds it to the outpost. Check Admin > Customisation > Blueprints shows `lab` applied, and that `https://drop.lab` asks you to sign in. If it does not, restart the authentik worker: `cd ~/docker/authentik && sudo docker compose restart worker`.
- **Kuma:** add an HTTP monitor `https://drop.lab/health` (expects `ok`), group Apps.
- **Check dash:** open `https://dash.lab`: Home, Settings (change accent, reload), Drop widget (send a note, it should show in `https://drop.lab`). The status dot top right turns red if a service is down.
- **Devices:** show a token with `grep -o 'windows:[0-9a-f]*' ~/docker/drop/.env`. Linux client `host/desktop/drop`, Windows `host/desktop/drop.ps1`, iPhone Shortcut: see `docs/drop.md`. The Windows/Laptop clients must trust the local CA like other `*.lab` names.
- Add a line to `docs/homenuc.md` when done (what was deployed, backup names).

## Roll back
```bash
cd ~/docker && sudo docker compose -f drop/compose.yaml down        # remove Drop
rm -rf dash && mv dash.bak-DATE dash && (cd dash && sudo docker compose up -d --force-recreate)
mv nginx/conf.d/drop.conf nginx/conf.d/drop.conf.off && sudo docker exec nginx nginx -s reload
cp authentik/blueprints/lab.yaml.bak-DATE authentik/blueprints/lab.yaml
```
`/srv/drop` keeps the stored files; delete it only if you want them gone.

## Not tested before this deploy
nginx config, the Authentik blueprint, docker compose files and the iPhone Shortcut were not run (no nginx/docker on the Windows PC). Python code, both web pages and the CLI/PowerShell clients were tested locally. Run the script stage by stage and read each result.
