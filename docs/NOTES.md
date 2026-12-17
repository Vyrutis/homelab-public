# homelab notes and to-do (keep this file current)

Server: Intel NUC8i3BEK2, Debian 13, hostname homelab, LAN 192.168.1.10, Tailscale 100.64.0.1 (name `homenuc`).
Repo (private): github.com/<user>/homelab. Full details: docs/homenuc.md and host/README.md in the repo. This file: `~/NOTES.md` on the NUC and `docs/NOTES.md` in the repo.
Updated 2026-12-12 evening.

## Start from a new machine (laptop)
1. SSH is key-only. Add the laptop's public key to `~/.ssh/authorized_keys` on the NUC (from a machine that already has access), then `ssh user@192.168.1.10` (home) or `ssh user@100.64.0.1` (Tailscale).
2. Away from home: install Tailscale, log in to the same tailnet. The NUC advertises 192.168.1.0/24 and split DNS sends `*.lab` to the NUC.
3. HTTPS names (`*.lab`): install and trust the local CA once. Download `http://192.168.1.10/lab-ca.crt`.
4. `gh repo clone <user>/homelab` for config. The live files are on the NUC (`~/docker/<service>`, `/srv/<service>`); the repo holds copies, refresh after changes.
5. Names (also logs = Dozzle, disks = Scrutiny, auth = Authentik, portainer): home, grafana, pihole, jellyfin, immich, audiobooks, kuma, prometheus, jellyseerr/seerr, vaultwarden, ntfy, desktop, failai, sonarr, radarr, prowlarr, qbit (all `<name>.lab`). Samba: `smb://192.168.1.10/share` (shows as "Shhh.." on iPhone), user `user`.

## Where secrets are (never in the repo)
- Shared password for Samba, File Browser, Sonarr, Radarr, Prowlarr, qBittorrent: `~/samba-password.txt` on the NUC.
- Compose `.env` files in `~/docker/*/`; ntfy topic `~/docker/ntfy/topic.txt`; desktop panel password `~/desktop-control/panel-password.txt`.
- Backup password `/etc/restic-password` (keep a copy off the NUC); CA private key `~/ca/ca.key`.
- Vaultwarden: https://homenuc.example.ts.net:8443 (Tailscale name must stay `homenuc`).

## Status
- 20+ containers up, backups: nightly restic ~03:30 to /srv/backups/restic, desktop pulls to /mnt/backup ~04:30. Last manual run 2026-12-11 23:13 OK (3 snapshots). The first scheduled night run had not happened yet when this was written: check with `sudo journalctl -u homenuc-backup --since "-1 day"`.
- The pull to /mnt/backup runs from the desktop only; it needs the desktop on at ~04:30 (timer is Persistent, runs at next boot).

## To do
- [ ] Add the laptop's SSH key to the NUC (see step 1). Laptop pull of the backups is not set up.
- [ ] Tailscale admin: remove dead global nameserver 100.64.0.2 (old Pi). Remove offline devices <old-device-1>, <old-device-2>, <old-device-3> if unused.
- [ ] iPhone: confirm "Shhh.." under Files > Browse > Shared; install Immich app, log in at https://immich.lab, turn on backup. Test QuickSync by uploading a video (not yet tested).
- [ ] Sonarr/Radarr: Prowlarr has no indexers; add your own legitimate sources. Library Import of existing media (/home/user/Videos/TV, /home/user/Downloads/movie; renaming is off). Seerr is connected (2026-12-12). VPN and port 6881 forward undecided.
- [x] 03:30 backup ran 2026-12-12 OK; desktop pull timer active. Failures now alert via ntfy; weekly restic check Sun 05:00.
- [x] Homepage tile for failai (Files group). 
- [ ] Deploy drop.lab (code in repo, see docs/drop.md): tokens, nginx, cert, Authentik blueprint, iPhone Shortcut, Kuma monitor.
- [ ] Minecraft server (ufw already allows 25565 from LAN, nothing running).
- [ ] Wake-on-LAN test (needs desktop powered off).
- [ ] Optional: router DNS fallback second server.
- [ ] Renew the CA cert before Dec 2027: add names to `~/ca/names.txt`, run `~/ca/issue.sh`.

## Rules for changes
Back up a file before editing (`.bak-YYYY-MM-DD`), note the change in docs/homenuc.md, copy changed files into the repo (host/ or docker/), commit, push.

## Desktop control (2026-12-12)
- `lab` on the desktop: `lab` health, `lab logs <c>`, `lab restart <c>`, `lab update <c>`, `lab open <name>`, `lab alerts`. Script in the repo `host/desktop/lab`.
- ntfy alerts also show as desktop notifications (`lab-alerts.service`, user unit).
- Next-round choices: picks sheet https://<link removed> (VPN, SSO coverage, port lockdown, DNS fallback, new apps).
