# homenuc / homelab (Intel NUC8i3BEK2, Debian 13) - services

Reach: `ssh user@192.168.1.10` (key only). Tailscale: homenuc 100.64.0.1, MagicDNS homenuc.example.ts.net.
Compose files: `~/docker/<service>/compose.yaml` on the NUC. Data: `/srv/<service>`. Seed for the install: `~/Projects/nuc`.

## Services and ports
| Service | Port | Notes |
|---|---|---|
| Jellyfin | 8096 (host net) | config cloned from laptop, started only after media copy |
| Pi-hole | 53, 8081 (LAN IP only) | router DNS not switched |
| Homepage (retired 2026-12-14, see Homelab picks applied) | - | replaced by dash at home.lab |
| Uptime Kuma | 3001 | monitors made in the UI |
| Grafana | 3002 | admin password in ~/docker/monitoring/.env; Node Exporter Full dashboard provisioned |
| Prometheus | 9090 (host net) | 90 d retention, scrapes node_exporter 9100, cAdvisor 8082; LAN blocked by ufw, Tailscale open |
| Immich | 2283 | official compose, .env holds DB password (mode 600), photos /srv/immich/library |
| Audiobookshelf | 13378 | /data/media/audiobooks, /data/media/podcasts (HDD) |
| Vaultwarden | 127.0.0.1:8222 | exposed only as https://homenuc.example.ts.net:8443 via `tailscale serve` (tailnet only, no funnel). Sign-ups and invitations off (account created 2026-12-11). Pi-hole local record points the ts.net name to 100.64.0.1 so LAN devices without Tailscale DNS resolve it. |

## Firewall notes
- ufw does NOT filter ports Docker publishes; only the router's NAT protects those. Services published on 0.0.0.0 are reachable from LAN and Tailscale.
- Containers reach host services only through explicit ufw rules: 172.16.0.0/12 -> 9100, 9090, 8096.

## Backups
- `/usr/local/bin/homenuc-backup` (restic), timer `homenuc-backup.timer` daily ~03:30. Repo set in `/etc/homenuc-backup.env`, password in `/etc/restic-password` (copy it somewhere off the NUC).
- Immich DB via `pg_dumpall` to /srv/backups/dumps; Vaultwarden via `/vaultwarden backup`.
- Currently the repo is LOCAL (/srv/backups/restic): protects against mistakes, not disk death. Target to be moved off the NUC.
- Excluded: /data (the media HDD), Prometheus data, Jellyfin cache, live postgres folder.

## Crash forensics
- Persistent journal enabled (/var/log/journal). After an unexpected shutdown: `journalctl -b -1 -e`, plus Prometheus `node_hwmon_temp_celsius` history in Grafana.
- Uptime Kuma on the NUC cannot report the NUC itself going down. Instead Grafana alerts "NUC rebooted" (via ntfy) after it comes back.

## nginx reverse proxy (names)
- Container `nginx` (host network, port 80), config `~/docker/nginx/{nginx.conf,conf.d/*.conf}`, one file per service. Reload: `sudo docker exec nginx nginx -s reload`.
- Names (plain http): home (dash), jellyfin, immich, audiobooks, kuma, grafana, prometheus, pihole as `<name>.lab`.
- DNS: Pi-hole on the NUC answers `*.lab` -> 192.168.1.10 (`misc.dnsmasq_lines`). Only works for devices that use 192.168.1.10 as DNS.
- Vaultwarden stays on its tailscale https address (needs https). Add a service = new conf.d file + reload (+ Homepage allowed hosts if it is Homepage).

## Wake / shut down the desktop from the NUC
- Panel: `desktop.lab` (port 80) or `http://100.64.0.1:8090` over Tailscale; nginx basic auth, user `user`, password in `~/desktop-control/panel-password.txt` on the NUC. Service `desktop-control` (python, 127.0.0.1:8091), code `~/desktop-control/server.py`.
- Wake: magic packet to desktop MAC 00:00:00:00:00:00 (broadcast 192.168.1.255). Needs BIOS Wake-on-LAN / PCIe wake on; NetworkManager profile `naminis` has wake-on-lan=magic.
- Shut down: NUC runs `ssh user@100.64.0.3 ~/.local/bin/remote-poweroff` via Tailscale SSH (`tailscale set --ssh` on the desktop, enabled 2026-12-11). polkit refuses poweroff from ssh, so the script asks the running Hyprland session (`hl.dsp.exec_cmd`) to run `systemctl poweroff`. It refuses while a shutdown inhibitor is active (a running game -> CachyOS game-performance).
- Security: Tailscale SSH lets any tailnet device allowed by the ACL log in as user on the desktop.

## Optimization pass 2026-12-11 (later)
- **Offsite copy:** desktop user timer `homenuc-backup-pull.timer` (daily ~04:30, Persistent) runs `~/.local/bin/homenuc-backup-pull`: rsync of the NUC restic repo to `/mnt/backup/config-bak/homenuc-restic` (+ dumps). `restic check` on the copy: no errors. Restore from the NUC repo tested (file compare OK). Repo password: /etc/restic-password on the NUC.
- **Auto updates:** unattended-upgrades (Debian security) on; Diun (`~/docker/diun`) checks container images daily 06:00 and notifies via ntfy (notify only, nothing updates by itself).
- **ntfy:** container on 8083, `ntfy.lab`, topic in `~/docker/ntfy/topic.txt` (unguessable name acts as the secret). base-url = http://100.64.0.1:8083 (what the iPhone subscribes to); upstream-base-url = https://ntfy.sh for iOS push (ntfy.sh only gets a hashed poll id, not message text). Grafana contact point `ntfy` + alert rules (CPU temp >85C, NUC rebooted in last 15 min, root disk >85%, scrape target down) provisioned from `~/docker/monitoring/grafana/provisioning/alerting`.
- **Immich:** `compose.override.yaml` gives immich-server /dev/dri (QuickSync) and runs the OpenVINO machine-learning image. QuickSync must still be switched on in Immich admin -> Video transcoding.
- **Seerr** (Jellyseerr's successor, image ghcr.io/seerr-team/seerr): `jellyseerr.lab` / `seerr.lab`, port 5055, config /srv/seerr/config. Needs Sonarr/Radarr-type tools to act on requests; alone it is a request inbox.
- **HTTPS:** local CA `~/ca` on the NUC (ca.crt copy at ~/Projects/nuc/lab-ca.crt on the desktop). nginx serves https on 443 for every name next to plain http. Wildcard `*.lab` is rejected by browsers, so names are listed one by one in `~/ca/names.txt`; add a name, run `~/ca/issue.sh` (cert valid 1 year, renew before Dec 2027). Devices must trust the CA once. `vaultwarden.lab` proxies Vaultwarden (its DOMAIN setting is still the Tailscale address).
- **QuickSync checked:** h264_qsv encode test inside the Jellyfin container ran at 11x. HDR tone mapping left off (OpenCL test failed, untested).

## Phone access over Tailscale (2026-12-11)
- Pi-hole also listens on 100.64.0.1:53 (`~/docker/pihole/compose.yaml`, backup `.bak-2026-12-11`).
- NUC advertises subnet route 192.168.1.0/24 (`tailscale set --advertise-routes=192.168.1.0/24`); must be approved in the Tailscale admin.
- `/etc/sysctl.d/99-homenuc-tailscale.conf`: ip_forward (v4/v6) + ip_nonlocal_bind (Pi-hole can bind the Tailscale IP before tailscaled is up). Undo: delete the file, `tailscale set --advertise-routes=`, remove the two 100.64.0.1 port lines.
- Tailscale admin DNS: custom nameserver 100.64.0.1, restricted to domain `lab` (split DNS).

## Samba share (2026-12-11)
- Share `share` -> `/srv/share` (owner user). Users: only `user`; password in `~/samba-password.txt` on the NUC (mode 600). Change with `sudo smbpasswd user`.
- Reachable from LAN (192.168.1.0/24) and Tailscale (100.64.0.0/10); `hosts allow/deny` in smb.conf, SMB2+ only, printers/homes sections removed. Original config: `/etc/samba/smb.conf.orig-2026-12-11`.
- Connect: Linux `smb://192.168.1.10/share` (or mount.cifs); iPhone Files -> Connect to Server -> `smb://192.168.1.10/share` (away from home use `smb://100.64.0.1/share` over Tailscale).
- `/srv/share` is in the daily restic backup (`/usr/local/bin/homenuc-backup`).
- Router DNS now hands out the NUC (192.168.1.10) as DNS; verified desktop uses it, ad domains return 0.0.0.0, `*.lab` resolves.

## Dash motion and sound layer (2026-12-15)
- New `fx.js` + `fx.css` (loaded last in index.html; if they fail the page still works). Backup of the old static dir: `~/docker/dash/static.bak-gui-2026-12-15`.
- Switching sections: swoosh sound (synthesized with WebAudio, direction follows up/down), an accent sweep over the screen, heading slide-in, cards rise in one after another. Cards also rise in as they first scroll into view. Tab highlight is one pill that glides between tabs. Small tick sounds on chips, buttons and switches. Speaker button in the desktop rail mutes it (localStorage `dash.sound`; hidden on phone). Reduced-motion setting turns all motion off.
- Home: Services is one line (a tick per monitor + "All 47 up") and unfolds by itself only when something is down; NUC shows CPU, memory, temperature, disk and unfolds "Network speed"; the "0 in Drop" pill is hidden when empty; empty Drop and Notes are compact rows; the side column sticks while it fits.
- Network: only online Tailscale devices, "Show N offline" toggle; speed card has bars. Storage: notice that /data (single USB drive) is not in the backup and not read by SMART. Desktop page tiles fill the page.
- Test rig: tunnel to 8097, local copy served by a throwaway proxy, headless browser over CDP, offscreen only.

## Homepage dashboard rebuild (2026-12-11)
- `https://home.lab` (also plain IP and Tailscale IP). On iPhone: Safari → Share → Add to Home Screen.
- Config `/srv/homepage/config` (old files in `bak-2026-12-11/`), compose `~/docker/homepage` (backup `compose.yaml.bak-2026-12-11`), secrets `~/docker/homepage/.env` (600, referenced as `{{HOMEPAGE_VAR_*}}`).
- Live tiles: NUC CPU/RAM/temp/network/disk/info (Glances), desktop On/Off (customapi → panel :8090 with basic auth; tap opens desktop.lab), Seerr, Pi-hole (v6 app password), Grafana, Prometheus; container status + CPU/RAM per service via `homepage-dockerproxy` (tecnativa socket proxy, CONTAINERS only, not published).
- Glances: `~/docker/glances`, image pinned `nicolargo/glances:4.3.3-full` (Homepage needs API v4; 5.x breaks it), host net :61208, processlist/containers off, `/` mounted at /rootfs. REST API is unauthenticated: only reachable via ufw rule 172.16.0.0/12 → 61208.
- New ufw rules: 172.16.0.0/12 → 61208 (glances), → 8090 (desktop panel).
- Plain links only (need user API keys): Jellyfin, Immich, Audiobookshelf, Uptime Kuma (needs a status page slug). Pi (homepi) tile removed.

## Hostname (2026-12-11)
- OS hostname is now `homelab` (was homenuc). Tailscale name deliberately PINNED to `homenuc` (`tailscale set --hostname=homenuc`) so the Vaultwarden address homenuc.example.ts.net:8443 keeps working. To rename Tailscale too: delete the stale offline `homelab` device in the Tailscale admin first, then update Vaultwarden DOMAIN, Homepage allowed hosts and every Bitwarden client URL.
- `homelab.lab` resolves via the wildcard; file/service names (homenuc-backup etc.) kept.
- Fixes same day: cAdvisor healthcheck probes :8082/healthz; Homepage allowed hosts include `lab` (backups `.bak-2026-12-11b`).

## Tailscale status (2026-12-11)
- Subnet route 192.168.1.0/24 approved, key expiry disabled for the NUC. iPhone on mobile data connected to the Samba share at smb://192.168.1.10/share (tested, works).

## File Browser and Immich QuickSync (2026-12-11)
- **File Browser Quantum** (maintained fork; replaced the archived original the same evening) at `failai.lab` (http+https): container `filebrowser`, image `ghcr.io/gtsteffaniak/filebrowser:stable`, runs as uid 1000, 127.0.0.1:8084, source "Failai" = `/srv/share` (same folder as the Samba share). Config `/srv/filebrowser/quantum/config.yaml` (also holds the SQLite DB), compose `~/docker/filebrowser`, admin password in its `.env` (reset from `.env` on every start). Login `user` + same password as Samba. nginx `conf.d/failai.conf`, `failai` in `~/ca/names.txt`. New files get 664/2775. Login API needs `X-Password` header (`POST /api/auth/login?username=user`).
- **Immich QuickSync:** set directly in the DB (`system_metadata` key `system-config`: ffmpeg.accel=qsv, accelDecode=true), previous value saved at `~/docker/immich/system-config.bak-2026-12-11.json`; immich_server restarted, healthy, config accepted. Undo = restore that JSON into the row + restart. A real video transcode in Immich not yet watched.

## Homepage restyle and tabs (2026-12-11)
- Flat dark zinc style in `/srv/homepage/config/custom.css` (system font, no external loads). Previous versions in `bak-2026-12-11/` (`custom.css.v2`, `settings.yaml.v2`, `settings.yaml.v3`, `services.yaml.v2`, `custom.js.v2`).
- Tabs: Home (category tiles, NUC stats, Desktop power), Apps (Media, Security), Monitoring (Status, NUC details), Settings (Network, Alerts and updates). Category tiles link to `#apps` etc.; `custom.js` switches the tab on those links.
- iPhone CA cert download: `http://192.168.1.10/lab-ca.crt` (or `http://100.64.0.1/lab-ca.crt` over Tailscale).

## Avahi / iPhone share name (2026-12-11)
- avahi-daemon (eno1 only, IPv4) announces `/etc/avahi/services/smb.service` with display name **Shhh..** so the share shows under Files -> Browse -> Shared at home. Samba's own mDNS registration turned off (`multicast dns register = no`) so only Shhh.. appears. ufw allows 5353/udp from the LAN. Glances container also uses 5353 (shared fine). Away from home use smb://100.64.0.1/share.
- Backups: daily copy to /mnt/backup judged enough (user, 2026-12-11).

## Sonarr / Radarr / Prowlarr / qBittorrent (2026-12-11)
- Compose `~/docker/arr` (lscr.io/linuxserver images, uid 1000, umask 002), shared Docker network `arr` (Seerr also joined it; compose backup `~/docker/seerr/compose.yaml.bak-2026-12-11`). Web UIs bound to 127.0.0.1 and fronted by nginx: `sonarr.lab` (8989), `radarr.lab` (7878), `prowlarr.lab` (9696), `qbit.lab` (8085 -> qBittorrent 8080). Names added to `~/ca/names.txt`, cert reissued. Configs in `/srv/arr/<app>` (in the daily restic backup, logs/MediaCover/Backups excluded).
- Login `user` + same password as Samba on all four (forms auth, required for everyone incl. LAN; verified unauthenticated API calls get 401/403).
- Paths: superseded 2026-12-14, see the "Media HDD" section (single `/data` mount, hardlinks on, renaming on for new media).
- Wired by API: qBittorrent as download client in Sonarr+Radarr; Sonarr+Radarr as apps in Prowlarr (full sync). NO indexers added, user picks them in Prowlarr. Seerr is on the network but not yet connected (add in Seerr UI -> Settings -> Services: host `sonarr`/`radarr`, port 8989/7878, API key from each app's Settings -> General, profile e.g. HD-1080p, root folder as above).
- qBittorrent: port 6881 not published and no UPnP (incoming peers need a router port forward); torrent traffic leaves on the home IP, no VPN container.
- Existing 106 GB of shows/movies: not imported; use Sonarr/Radarr "Library Import" in the UI when ready.
- Light theme (2026-12-12): theme light, slate, silver borders, coloured charts. Dark versions on the NUC: /srv/homepage/config/bak-2026-12-11/custom.css.v3, settings.yaml.v4.

## Repo (2026-12-12)
- Config mirrored to the private GitHub repo <user>/homelab: `docker/`, `homepage/`, `host/` (system files, see `host/README.md`), this doc. Secrets stay on the NUC. After a change, refresh the copy and push.
- Handover notes and to-do list: `~/NOTES.md` on the NUC, `docs/NOTES.md` in the repo (2026-12-12).

## Authentik and Portainer (added 2026-12-12 night, documented later)
- **Authentik** 2026.11.0 (`~/docker/authentik`, server + worker + postgres 16), `auth.lab` -> 127.0.0.1:9001. Blueprint `~/docker/authentik/blueprints/lab.yaml` defines: Grafana (OIDC, `authentik Admins` -> Grafana Admin), Portainer and Prometheus (forward auth via nginx `auth_request`, outpost path `/outpost.goauthentik.io`). Secrets in `.env` (600); admin password `~/authentik-password.txt` on the NUC. Docker network `sso` joins Grafana and Authentik.
- `.env` stray line removed 2026-12-13 (it was the unused 16-char tail of a base64 key that wrapped at 64; the running AUTHENTIK_SECRET_KEY is the 64 chars on its own line, so no logins changed). Backup `.env.bak-2026-12-13`.
- **Portainer CE** 2.45.4 (`~/docker/portainer`), 127.0.0.1:9000, `portainer.lab` behind Authentik; admin password file `~/docker/portainer/admin-password.txt`.

## Improvements 2026-12-12 (evening)
- **Seerr connected** to Sonarr + Radarr (API, host `sonarr`/`radarr`, HD-1080p, roots as above, season folders, default servers). Backup `/srv/seerr/config/settings.json.bak-2026-12-12`.
- **Failure alerts:** `/usr/local/bin/notify-failure <unit>` + `notify-failure@.service` post to ntfy (priority high, last 8 journal lines). `homenuc-backup.service` has `OnFailure=notify-failure@%n.service` (backup `.bak-2026-12-12`).
- **Weekly repo check:** `homenuc-backup-check.timer` (Sun 05:00) runs `restic check --read-data-subset=5%`, alerts on failure. First run 2026-12-12: OK.
- **Homepage:** Apps tab groups **Downloads** (Sonarr, Radarr, Prowlarr, qBittorrent with live widgets) and **Files** (File Browser, Samba link). Monitoring tab: Disk health (Scrutiny widget), Logs (Dozzle). Homepage joined the `arr` network; keys in `~/docker/homepage/.env` (`HOMEPAGE_VAR_SONARR_KEY`, `_RADARR_KEY`, `_PROWLARR_KEY`, `_QBIT_PASS`). Backups `*.pre-arr-2026-12-12` in `bak-2026-12-11/`, compose/.env `.bak-2026-12-12`.
- **Dozzle** (`~/docker/dozzle`, 127.0.0.1:8087) at `logs.lab`, nginx basic auth with the desktop panel login (`desktop.htpasswd`, user user).
- **Scrutiny** (`~/docker/scrutiny`, omnibus, 127.0.0.1:8086, on `arr` network for Homepage) at `disks.lab`. NVMe SMART passed 2026-12-12. Alerts to ntfy via `/srv/scrutiny/config/scrutiny.yaml` (600, holds the topic). Test notification delivered.
- `logs` and `disks` added to `~/ca/names.txt`, cert reissued.

## Desktop side (2026-12-12)
- **`lab` command** (`~/.local/bin/lab`, fish completions `~/.config/fish/completions/lab.fish`): `lab` (health: temp, disk, broken containers, last backup), `lab ps`, `lab logs <c> [n]`, `lab follow <c>`, `lab restart <c>`, `lab update <c|folder>` (compose pull + up, refuses Pi-hole without `--force`), `lab open [name]`, `lab backup`, `lab alerts`, `lab ssh`. Falls back to the Tailscale IP when away.
- **Desktop alerts:** user service `lab-alerts.service` runs `~/.local/bin/lab-alerts-listen`, streams the ntfy topic (Tailscale IP, LAN fallback) and shows each message via notify-send (app name Homelab; priority >= 4 -> critical). Topic copy in `~/.config/homelab/ntfy-topic` (600). Undo: `systemctl --user disable --now lab-alerts`. 2026-12-14 rework: priority 4-5 always pops (critical); priority 3 pops, held and digested after a game ends; priority 1-2 history only; diun Down+Up within 90 s dropped; markdown stripped, icons from tags; resumes from last message id (replays up to 24 h missed); history in `~/.local/state/lab-alerts/history.jsonl`. Repo copy: `~/Projects/homelab/host/desktop/lab-alerts-listen`.
- Picks sheet for the next round: https://<link removed>
- **Backup coverage:** `/usr/local/bin/homenuc-backup` now also backs up `/srv/seerr`, `/srv/filebrowser`, `/srv/ntfy`, `/srv/scrutiny/config` (backup `.bak-2026-12-12`; snapshot verified). OnFailure alert tested end to end with a throwaway failing unit.
- **Diun:** ntfy topic moved from compose.yaml into `~/docker/diun/.env` (600), so the compose file is safe in the repo.
- **Desktop alerts while gaming:** priority >= 4 (backup failure, disk warning) pops up anyway; priority 3 is held and shown as one digest when the game ends (changed 2026-12-14, was dropped). Game check = `pgrep -x cs2`, `-x gamescope`, `-f AppId=730` (no longer matches `cs2-dash`).
- **Grafana alerts added:** "Free memory below 10 percent" (10 min) and "A container keeps restarting" (more than 2 starts in 15 min, cAdvisor). Backup `rules.yml.bak-2026-12-12`; both loaded with health ok. Repo now carries `rules.yml` (not `ntfy.yml`, which holds the topic).
- **Correction, restart loops:** the Grafana "container keeps restarting" rule was removed again (`deleteRules` in rules.yml). cAdvisor's `container_start_time_seconds` does not change on Docker restart-policy restarts (tested: 27 restarts, metric 0). Replaced by `/usr/local/bin/container-restart-watch` + `container-restart-watch.timer` (every 5 min; compares `docker inspect` RestartCount with `/var/lib/container-restart-watch/counts`; more than 2 new restarts sends a high-priority ntfy alert). Tested end to end with a throwaway looping container (removed).

## Picks applied (2026-12-12, evening round 2)
- **Single sign-on** (Authentik forward auth, same pattern as Portainer): sonarr, radarr, prowlarr, qbit, failai, backups `.lab` now redirect to auth.lab (group "authentik Admins", implicit-consent flow). Port 80 redirects to https on those names. Blueprint `~/docker/authentik/blueprints/lab.yaml` (backup `.bak-2026-12-12`), applied with `ak apply_blueprint`; providers attached to the embedded outpost. Apps still talk to each other by container name (Prowlarr -> sonarr:8989/radarr:7878, *arr -> qbittorrent:8080), so syncing is unaffected. App logins kept.
- **Ports to localhost:** Homepage 3000, Kuma 3001, Grafana 3002, Seerr 5055 now bind 127.0.0.1 (compose backups `.bak2-2026-12-12`); use home/kuma/grafana/jellyseerr `.lab`. Grafana joined the `arr` network so Homepage reaches `grafana:3002`; Seerr widget uses `seerr:5055`. Immich 2283 and Audiobookshelf 13378 left on 0.0.0.0 (phone apps over Tailscale may use them; on the picks sheet).
- **Speedtest Tracker:** `~/docker/speedtest`, speed.lab (own login: user admin@homelab.local, password in `~/docker/speedtest/.env`), runs 03:30/09:30/15:30, results never pruned (`PRUNE_RESULTS_OLDER_THAN=0`), data `/srv/speedtest/config` (in backup). Homepage tile in Status.
- **Backrest:** `~/docker/backrest`, backups.lab behind SSO (Backrest's own auth disabled). Repo `/srv/backups/restic` mounted read-only, flag `--no-lock`, prune and check schedules disabled, no plans. Config `/srv/backrest/config/config.json` (600, holds the repo password, not in the git repo). Restores go to `/srv/backrest/restore`.
- **Minecraft (prepared, not started):** `~/docker/minecraft/compose.yaml`, Paper latest, 4 GB, port 25565, data `/srv/minecraft/data` (in backup). Image pulled. Start: uncomment `EULA: "TRUE"` then `sudo docker compose up -d`.
- **Docker log limits:** `/etc/docker/daemon.json` json-file 10m x 3 (validated with `dockerd --validate`). Takes effect for containers created after the next Docker restart/reboot; dockerd NOT restarted (Pi-hole = house DNS). New stacks have per-service logging limits. Logs were 11 MB total.
- **Homepage widgets for Jellyfin/Immich/ABS:** added commented out in services.yaml; need API keys as `HOMEPAGE_VAR_JELLYFIN_KEY`, `_IMMICH_KEY`, `_ABS_KEY` in `~/docker/homepage/.env`, then uncomment.
- Backup paths now also `/srv/speedtest/config /srv/backrest/config /srv/minecraft/data` (backup `.bak2-2026-12-12`).
- Speedtest Homepage widget uses version 2 with a read-only API token (`HOMEPAGE_VAR_SPEEDTEST_KEY` in `~/docker/homepage/.env`, created server-side). API answers "no results" until the first scheduled run.
- Backrest restore tested 2026-12-12: restored `docker/dozzle/compose.yaml` from the latest snapshot to `/restore` (API needs planId `_unassociated_` for snapshots made outside Backrest), byte-identical, no repo locks left.
- Speedtest verified 2026-12-12 20:46: manual run (RunSpeedtest action) completed, about 940/934 Mbit/s, 1.3 ms; Homepage speed tile returns the data.

## Everything over Tailscale (2026-12-13)
- Every service already answered on the Tailscale IP 100.64.0.1 (nginx 80/443, Jellyfin 8096, Immich 2283, ABS 13378, ntfy 8083, panel 8090, Samba). The gap was DNS: over Tailscale, `*.lab` returned the LAN IP 192.168.1.10, so it only worked with subnet routes accepted (Linux clients default off) and broke on remote networks that also use 192.168.1.0/24.
- New container `tailnet-dns` (`~/docker/tailnet-dns`, CoreDNS, host network, bound to 100.64.0.1:53 only): answers `*.lab` and `lab` -> 100.64.0.1, empty AAAA, forwards anything else to Pi-hole 192.168.1.10. The Tailscale admin split DNS (`lab` -> 100.64.0.1) now lands here.
- Pi-hole no longer listens on 100.64.0.1:53 (compose backup `~/docker/pihole/compose.yaml.bak-2026-12-13`). LAN clients still get 192.168.1.10 from Pi-hole, nothing changed for them.
- Verified from the desktop: tailnet answer 100.64.0.1, LAN answer 192.168.1.10, https on that IP works for home/grafana/jellyfin/immich/sonarr/vaultwarden/auth. Off-LAN (phone on mobile data) not tested yet.
- Away from home: Samba at `smb://100.64.0.1/share` (does not depend on the subnet route). Homepage Samba tile text updated.
- Undo: `cd ~/docker/tailnet-dns && sudo docker compose down`, restore the Pi-hole compose backup, `cd ~/docker/pihole && sudo docker compose up -d`.

## Homepage check + desktop terminal (2026-12-13)
- Rendered all tabs headless (puppeteer-core + Zen, never on screen). Every tile links to a working app. Fixes: default bookmarks (Github/Reddit/YouTube) removed (`bookmarks.yaml` = `[]`); CPU model name no longer runs into "% Used" (custom.css, ellipsis); Network tile showed 0 b/s because 1 s polling got Glances replies without `bytes_recv` -> `refreshInterval: 5000` (verified 27 Mbit/s during a download); Tailnet DNS container tile under Settings -> Network. Backups `bak-2026-12-11/*.bak-2026-12-13`.
- Known gaps: Jellyfin/Immich/ABS tiles have no data (API keys missing), Uptime Kuma has 0 monitors (its dot only means the container runs). Arr/Seerr zeros are real (no indexers, library not imported).
- **Desktop terminal** `term.lab`: nginx `conf.d/term.conf` (Authentik forward auth, app "Desktop terminal", 1 h websocket timeout) -> ttyd on 127.0.0.1:7681 (`/etc/systemd/system/desktop-term.service`, user user) running `ssh -t user@100.64.0.3` (Tailscale SSH to the desktop). Each browser tab = new fish login on the desktop (not the kitty window itself). Homepage tile Desktop -> Terminal. `term` added to `~/ca/names.txt`, cert reissued.
- ttyd binary: Debian 13 has no package; upstream static 1.7.7 to `/usr/local/bin/ttyd` (pending). Then `sudo systemctl enable --now desktop-term`.
- Tailscale SSH from the NUC to the desktop is in **check** mode (asks for a browser login), which also blocks `remote-poweroff`. Change the Tailscale ACL ssh rule for src homenuc -> desktop from `check` to `accept`, or approve the printed link each time.

## Uptime Kuma monitors (2026-12-13)
- Kuma had 0 monitors. Seeded 44 directly in `/srv/kuma/kuma.db` with Kuma stopped (backup `kuma.db.bak-2026-12-13`): Apps (11, real https names + health paths), Behind sign-in gates (9, 302/401 = nginx + Authentik answering), Backends (sonarr/radarr/prowlarr/qbittorrent/scrutiny by container name), Containers (16, state via the read-only `homepage-dockerproxy`), Network (Pi-hole DNS, Tailnet DNS, ping 1.1.1.1). 60 s interval, alert after 2 retries.
- Notification `ntfy` (default, priority 4, http://192.168.1.10:8083, topic from `~/docker/ntfy/topic.txt`). Tested end to end: stopped Diun, "diun Down" arrived after 171 s.
- Status page `homelab` (https://kuma.lab/status/homelab, published, not indexed); Homepage Uptime Kuma tile now shows up/down/uptime via slug `homelab`.
- Kuma compose (backup `.bak-2026-12-13`): `dns: 192.168.1.10`, joined `arr` and `homepage_default`. ufw: 172.16.0.0/12 -> 80,443 (containers -> nginx) and -> 53.
- Monitors use ignore_tls (container does not trust the local CA). Not included: Samba, desktop panel, term.lab (until ttyd runs).
- Follow-up same day (backup `kuma.db.bak2-2026-12-13`): ntfy priority lowered to 3 so Kuma alerts do not pop up while gaming (lab-alerts only shows >= 4 then); gate monitors now accept only 300-399/401, so a gate that fails open (200 without login) turns red. All 9 gates verified up. Terminal tile says "setup not finished" until ttyd runs.
- 2026-12-13: ttyd 1.7.7 installed by the user (checksum OK), `desktop-term` enabled and running. Verified: listens 127.0.0.1:7681 only; websocket with a foreign Origin refused, own origin 101; term.lab `/`, `/token`, `/ws` all 302 to Authentik without a session. Real session through an ssh tunnel reaches Tailscale SSH and stops at its "additional check" login link (ACL check mode). Tile label back to normal.
- 2026-12-13: Tailscale SSH rule changed by the user: autogroup:member -> autogroup:self, users autogroup:nonroot only, check mode Off (accept); root over Tailscale SSH no longer allowed. Verified: NUC -> desktop `ssh -o BatchMode=yes` works without approval.

## CS2 dashboard: cs2-dash (2026-12-13)
- **What:** live match companion (phone page) + demo stats in Grafana. Source: desktop `~/Projects/cs2-dash` (architecture in `docs/architecture.md`), NUC copy `/srv/cs2dash/src`.
- **NUC:** `~/docker/cs2` (compose + `.env`, chmod 600: GSI token, SteamID, ntfy topic = alerts topic). Containers `cs2dash-gsi` (127.0.0.1:3011) and `cs2dash-ingest` (watches `/srv/cs2dash/inbox`). Run as uid 1000; data in `/srv/cs2dash/data/cs2dash.db` (SQLite, rollback journal, not WAL, so Grafana can read it from a `:ro` mount).
- **Web:** `cs2.lab` (nginx `conf.d/cs2.conf`, no SSO, `proxy_buffering off` for the live feed). CS2 posts to `http://cs2.lab/gsi`.
- **Grafana:** `GF_PLUGINS_PREINSTALL: frser-sqlite-datasource`, mount `/srv/cs2dash/data:/cs2dash:ro`, datasource `cs2dash`, dashboard "CS2 overview" (SteamID preset). Compose backup `compose.yaml.bak-2026-12-13`.
- **Desktop:** `gamestate_integration_cs2dash.cfg` in CS2 `game/csgo/cfg/` (has the token, chmod 600; read at CS2 launch). Demos: download in CS2 (Watch -> Your Matches), then run `~/Projects/cs2-dash/desktop/sync-demos.sh` (manual for now; no timer).
- **Also:** Kuma monitor "CS2 dash" (https://cs2.lab/health, Apps group), Homepage tile under Desktop (homepage can't resolve *.lab: it calls `http://192.168.1.10/state` with `Host: cs2.lab`), `/srv/cs2dash/data` added to `homenuc-backup` (script backup `.bak-2026-12-13`).
- **Update:** rsync the repo to `/srv/cs2dash/src`, then `cd ~/docker/cs2 && docker compose up -d --build`.
- **Skips:** demo playback/spectating and deathmatch/casual are not logged (live page still shows them).
- **Capture (temporary):** `CS2DASH_CAPTURE_DIR=/data/captures` in `~/docker/cs2/.env` keeps every GSI payload (token removed) in `/srv/cs2dash/data/captures/`. Delete that line + rebuild when enough real matches are in.
- **Not verified yet:** a real CS2 match through GSI; parsing a real demo; where CS2 saves downloaded demos; the sync script.

## Round 2 picks applied (2026-12-13)
- **Speed test** now also runs at 21:30: `SPEEDTEST_SCHEDULE "30 3,9,15,21 * * *"` (`~/docker/speedtest/compose.yaml`, backup `.bak-2026-12-13`). It may land during an evening match.
- **One login in front of Homepage, Uptime Kuma and Pi-hole:** Authentik forward auth like sonarr. Blueprint providers `home-/kuma-/pihole-provider`, apps Homepage, Uptime Kuma, Pi-hole, group "authentik Admins", attached to the embedded outpost (blueprint backup `.bak-2026-12-13`). nginx `home.conf`, `kuma.conf`, `pihole.conf` (old copies in `~/docker/nginx/bak-2026-12-13-sso/`); port 80 redirects to https.
  - `home.conf` now has a separate default server: a bare IP or unknown name serves only `/lab-ca.crt` (still public, for phones) and redirects everything else to https://home.lab.
  - Not affected: Homepage widgets (server-side, by container name/IP: `uptime-kuma:3001`, Pi-hole `192.168.1.10:8081`), the CS2 tile (IP + Host cs2.lab). Kuma checks for Homepage and Pi-hole moved off the .lab names (those would only test the login page): monitor 1 = `http://homepage:3000/` with header Host: home.lab, monitor 11 = `http://192.168.1.10:8081/admin/` (Kuma DB backup `kuma.db.bak4-2026-12-13`); both up after the change. No push monitors exist, so nothing else posts to kuma.lab.
  - Pi-hole's own port `192.168.1.10:8081` is still open on the LAN with Pi-hole's own password (the Homepage widget uses it). Closing it means a Pi-hole restart, which drops house DNS for a few seconds.
- **Weekly auto-update** `homelab-autoupdate` (`/usr/local/bin`, system timer Sun 06:00, Persistent): pull + `up -d` for ntfy, kuma, dozzle, scrutiny, speedtest only; then a 60 s health check and dangling-image prune. ntfy summary only when something changed (priority high on problems). Never touches databases, Immich, Pi-hole, Authentik, Vaultwarden, Jellyfin or the *arr apps. First run 2026-12-13: updated homepage (dockerproxy) + speedtest, everything healthy, summary arrived. Repo copy `host/nuc/autoupdate/`.
- **Immich / Audiobookshelf ports:** waiting on the user to switch both phone apps to the https .lab names and test on mobile data. Then rebind 2283/13378 to 127.0.0.1 and update the Homepage widget URLs.
- **Authentik login name** (2026-12-13): the only account `akadmin` was renamed to `user` (same password; the user had tried `user` and got "invalid"). The built-in "authentik Bootstrap" blueprint is disabled, otherwise it would recreate `akadmin` with the `.env` bootstrap password. DB dump before the change: `~/docker/authentik/db-before-rename-2026-12-13.sql.gz`. Password change: https://auth.lab/if/user/#/settings.
- **Immich LAN port closed** (2026-12-13): user's iPhone app now uses https://immich.lab (seen in nginx log). `~/docker/immich/compose.yaml` port is `127.0.0.1:2283:2283` (backup `.bak-2026-12-13`); nginx proxies to 127.0.0.1:2283, so immich.lab works; `192.168.1.10:2283` refused. Homepage Immich widget (still commented) must not use `host.docker.internal:2283` any more when enabled. Audiobookshelf 13378 still open (phone app not switched yet).
- **iPhone off Wi-Fi** (2026-12-13): .lab names only resolve away from home if the iPhone Tailscale app has **Use Tailscale DNS** on (split DNS lab -> 100.64.0.1). It was off; turning it on fixed Immich on mobile data. Same setting needed on any new phone/laptop.
- **Homepage tiles for Jellyfin / Immich / Audiobookshelf on** (2026-12-13): keys in `~/docker/homepage/.env` (`HOMEPAGE_VAR_JELLYFIN_KEY`, `_IMMICH_KEY`, `_ABS_KEY`, added by the user). Jellyfin 12.4 rejects the old `api_key`/X-Emby-Token, so the widget needs `version: 2` (MediaBrowser Token header). Immich widget `http://immich_server:2283` (version 2), ABS `http://audiobookshelf:80`; Homepage joined the `immich_default` and `audiobookshelf_default` networks (compose backup `.bak-2026-12-13-keys`, services.yaml backup in `config/bak-2026-12-11/`). Verified via Homepage proxy: Jellyfin 12 movies / 1 series, Immich 18 photos, ABS 0 libraries (none set up yet). Homepage's own log prints `api_key` URLs on v1-style errors: recreate the container to clear it.
- **Audiobookshelf renamed to https://knygynas.lab** (2026-12-13): nginx `audiobooks.conf` serves knygynas.lab; old `audiobooks.lab` 301-redirects to it. Certificate reissued with `knygynas` and `cs2` added to `~/ca/names.txt` (cs2.lab had been missing, so phones got a warning there); backups `*.bak-2026-12-13`. Homepage link and Kuma monitor 4 (`/healthcheck`) moved to the new name (Kuma DB backup `kuma.db.bak5-2026-12-13`). DNS needs nothing: Pi-hole and tailnet-dns answer every *.lab.

## Audiobookshelf port closed (2026-12-13)
`~/docker/audiobookshelf/compose.yaml` now publishes `127.0.0.1:13378:80` (was LAN-wide). Reach it only at https://knygynas.lab (nginx). Homepage tile uses `audiobookshelf:80` over the Docker network. Backup: `compose.yaml.bak-2026-12-13`.

## Pi-hole admin port closed (2026-12-13)
`~/docker/pihole/compose.yaml`: admin now `127.0.0.1:8081:80` (was LAN). DNS port 53 unchanged. nginx `pihole.conf` proxies to `127.0.0.1:8081`; Homepage and Kuma joined `pihole_default` and reach it as `http://pihole:80` (Kuma monitor 11 = `http://pihole/admin/`). Backups: `*.bak-2026-12-13-p8081`, `kuma.db.bak6-2026-12-13`.

## Notes web (2026-12-14)
- `notes-web` container (`~/docker/notes-web`, port 127.0.0.1:8095): browser notepad at https://notes.lab behind Authentik. Details in notes-sync.md.

## Custom dashboard dash.lab (2026-12-14)
- Built next to Homepage (home.lab is untouched; retire it when satisfied). Repo `~/Projects/homelab/docker/dash`, deployed to `~/docker/dash` on the NUC (rsync, `sudo docker compose up -d`; static files are mounted live, `server.py` changes need a container restart). Container `dash`, host network, 127.0.0.1:8097; nginx `conf.d/dash.conf` + Authentik provider `dash-provider` / app `dash` (blueprint lab.yaml, backup `.bak-2026-12-14b`); `dash` added to `~/ca/names.txt` (cert reissued).
- Layout: apps icons + CS2 card (top); services by Kuma group (status page `homelab`) and NUC stats (Glances) ; Desktop PC (Wake / Shut down via desktop-control :8091, Terminal -> term.lab); My links.
- Edit apps/icons/terminal/Grafana link: `docker/dash/config.json` (icons in `static/icons`, dashboard-icons PNGs; restart container). My links are edited on the page (Edit button) and saved in `/srv/dash/data/links.json` (seed links in config.json).
- CS2 card: live GSI state from cs2dash :3011/state, last match from `/srv/cs2dash/data/cs2dash.db` (mounted read-only). Tapping it opens a stats overlay (totals, last 10 matches) with a link to the Grafana "CS2 overview".
- POSTs need header `X-Dash: 1`. Data refresh only while the tab is visible.

### Update 2026-12-14 (dash v3)
- Logo (2026-12-14): `static/logo.svg`, a cat sleeping on a server (colours from the dash palette: acc #9db8f5, card #262a33, ok #7bd3a0), shown at 38 px left of the Homelab title in `index.html`. Edit the SVG to recolour; tab icon is still `icons/notes.png`.
- Title is Homelab again. Apps are grouped by category (Media, Files and passwords, Downloads, Monitoring, System).
- Services card: category chips open a list. One row per item: icon, name, state, on/off switch, gear (settings sheet: status, Docker info, Open/Logs/Restart, display name/category/hide, saved in `/srv/dash/data/settings.json`).
- Docker control goes through two socket proxies on 127.0.0.1: `dash-dockerproxy-ro` (:2377, list/inspect only) and `dash-dockerproxy` (:2376, POST only start/stop/restart; create and exec return 403, tested; stop/restart also allow `kill`).
- Locked (no toggle/restart): nginx, authentik-*, pihole, tailnet-dns, dash, both proxies, homepage-dockerproxy, uptime-kuma. Monitors without a container show a "monitor" tag.
- CS2 card links to `/cs2`: hero with map image, stat tiles, form, K/D trend, CT/T rounds, map cards, match list with per-round strip. Map images in `static/maps`, icons in `static/icons`.
- Repo: `~/Projects/homelab/docker/dash` (uncommitted). Deploy: rsync, then `sudo docker compose up -d` (restart `dash` after server.py/config.json edits).
- Hidden services: "Show hidden" link under the Services chips lists them (dimmed); open the gear and untick Hide, or Reset.
- Reach: :8097 and :2376/:2377 are open to any process on the NUC's own 127.0.0.1; only nginx adds Authentik sign-in.

## ntfy topic renamed (2026-12-14)
- Topic is now `<ntfy-topic>` (was a random 18-char name; user wanted something typeable on the iPhone). Changed in NUC `~/docker/{ntfy/topic.txt,diun/.env,cs2/.env,monitoring/grafana/provisioning/alerting/ntfy.yml}` and `/srv/scrutiny/config/scrutiny.yaml` (`.bak-2026-12-14` next to each), and desktop `~/.config/homelab/ntfy-topic`. Diun, cs2-dash, Grafana, Scrutiny restarted. Phone must subscribe to `<ntfy-topic>` (old topic is dead).
- Security: the topic is no longer a secret; ntfy is only reachable over the LAN/Tailscale, so anyone on those could read or post.

## iPhone ntfy app (2026-12-14)
- Server `http://100.64.0.1:8083` (Tailscale on), topic `<ntfy-topic>`, no login. One topic for all sources; iOS push goes through the ntfy.sh relay. The phone shows every message; the filtering above is desktop-only (phone has a per-topic minimum priority).
- Gotchas: iOS Smart Punctuation turns a typed `-` into a long dash and the Subscribe button stays grey; autocorrect adds trailing spaces. Test topic `test123` can be deleted from the app.
- The web page `ntfy` UI on the server says "No subscriptions": that is only the browser, not an error.

### Authentik check 2026-12-14
- Grafana OIDC login failed with "invalid_request / request is otherwise malformed". Cause: authentik 2026.11 needs `grant_types` on OAuth2 providers; the blueprint left it empty. Fixed in `lab.yaml` (`authorization_code`, `refresh_token`); backup `lab.yaml.bak-2026-12-14c`. Authorize now redirects into the sign-in flow.
- Behind Authentik forward-auth (nginx): home, kuma, prometheus, failai, sonarr, radarr, prowlarr, qbit, portainer, backups, term, notes, pihole, dash. Grafana = OIDC.
- Own login only (no Authentik): jellyfin, immich, jellyseerr/seerr, vaultwarden, ntfy, audiobooks/knygynas. Basic auth: desktop, logs. No login at all: cs2, disks (scrutiny), speed.
- Dash: Desktop controls moved to their own page `/desktop`; the home card links to it.

## Dash panel + Drop deployed (2026-12-14)
- Branch feature/dash-panel (made on the Windows PC) deployed with `host/desktop/deploy-dash-drop`, merged to main (81b0be9). Backups on the NUC: `~/docker/dash.bak-2026-12-14`, `authentik/blueprints/lab.yaml.bak-2026-12-14`, `/usr/local/bin/homenuc-backup.bak-2026-12-14`.
- Drop: container `drop` (127.0.0.1:8098), `drop.lab` behind Authentik, data `/srv/drop` (in nightly backup), tokens in `~/docker/drop/.env` (iphone/desktop/windows/laptop/dash). Details: repo docs/drop.md, docs/deploy-dash-drop.md.
- Tested: pages 200, Authentik blueprint applied, drop.lab and dash.lab redirect to sign-in, token API post/list/delete, dash Drop widget. Not done: Kuma monitor for https://drop.lab/health, real browser sign-in, device clients.
- Authentik 2026-12-14: default-authentication-login session_duration changed from seconds=0 (cookie dies when browser closes) to days=30 so devices stay signed in; set in DB via ak shell, not in the blueprint.

## Media HDD (2026-12-14)
- Drive: Seagate Barracuda ST2000DM008 (serial <SERIAL>, SMR, 24,308 h at install) in an ASMedia USB 3 dock (UAS). Stable path `/dev/disk/by-id/ata-ST2000DM008-2UB102_<SERIAL>`. GPT, one ext4 partition, label `media`, `-m 0`, UUID 1938b208-cae0-464d-b96c-ba3b01b562b9. A Skyhawk ST2000VX008 was rejected (pending sectors 584 -> 6624). A second Barracuda was tested clean and kept as a spare by the user. Single drive: no mirror, no redundancy.
- Mount: `/data` via fstab (`defaults,noatime,nofail,x-systemd.device-timeout=30s`). The empty mountpoint is `chattr +i`, so containers cannot write media onto the NVMe if the drive is missing. docker.service is NOT dependent on the mount (Pi-hole is house DNS).
- Layout: `/data/media/{tv,movies,audiobooks,podcasts,music}`, `/data/torrents/{tv,movies,incomplete}`, owner 1000:1000, mode 2775. Only media lives there; app configs, Immich photos and databases stay on the NVMe; restic does not back up `/data`.
- Containers: sonarr, radarr, qbittorrent each mount `/data:/data` (one filesystem => hardlinks and instant moves; hardlink test passed). Jellyfin mounts `/data/media/tv` at `/home/user/Videos/TV` and `/data/media/movies` at `/home/user/Downloads/movie` (container paths unchanged so watch history keeps matching; 118 played of 125 rows verified after cutover). Audiobookshelf: `/data/media/audiobooks:/audiobooks`, `/data/media/podcasts:/podcasts`. Compose backups `compose.yaml.bak-2026-12-14-hdd`.
- Sonarr root `/data/media/tv`, Radarr root `/data/media/movies` (old roots removed, both empty). qBittorrent `DefaultSavePath=/data/torrents`, temp `/data/torrents/incomplete/`, categories tv-sonarr -> `/data/torrents/tv`, radarr -> `/data/torrents/movies` (backups `*.bak-hdd`). Seerr `activeDirectory` updated (backup `settings.json.bak-hdd`). Naming for NEW media: Sonarr renaming on, series folder `{Series TitleYear} [tvdbid-{TvdbId}]`; Radarr renaming on, folder `{Movie CleanTitle} ({Release Year}) [tmdbid-{TmdbId}]`. Existing files are not renamed.
- Boot guard: `media-containers.service` (oneshot, after `data.mount`, restarts jellyfin/sonarr/radarr/qbittorrent/audiobookshelf; OnFailure -> ntfy). `hdd-health.timer` daily 06:30 runs `/usr/local/bin/hdd-health`: SMART PASSED, attributes 5/187/197/198 = 0, `/data` mounted, use < 90%; failure -> ntfy. Scrutiny is not given the USB drive (a missing device would stop its container).
- Copy: rsync -aH of ~106 GB, then `rsync -anc` checksum dry-run of tv, movies, audiobooks: empty diff. Config backup `/srv/backups/jellyfin-config-pre-hdd-2026-12-14.tgz`. Extended SMART self-test started 2026-12-14 (done about 23:03).
- After cutover a Jellyfin library scan left 889 items and 118 played / 125 UserData rows unchanged. Known bad source file: Mad Men S06E03 (Collaborators) has a zeroed EBML header (ffprobe fails; identical on the NVMe original), so it needs a re-download.
- NVMe originals DELETED 2026-12-15 on the user's instruction (`~/Videos/TV` 76 G, `~/Downloads/movie` 30 G, `/srv/media/*` 1 G; root went 163 G -> 57 G used). Verified first with `rsync -anc` checksum dry-runs: nothing missing or different on the HDD for tv, movies, audiobooks; no container mounted the originals. An empty `/srv/media` dir remains (needs root to remove). **The media now exists ONCE, on one USB drive, and restic does not cover /data.** The user accepted this (no spare disk, no encryption for now).

## Dash picks round (2026-12-14)
Deployed to ~/docker/dash (backup ~/backups/dash-2026-12-14-1953.tgz + settings json). Added PIHOLE_KEY to ~/docker/dash/.env. New host timer `dash-status.timer` (script /usr/local/bin/dash-status). nginx dash.conf: PWA files exempt from Authentik (backup ~/backups/nginx-dash.conf.bak). Details: repo docs/dash.md.

## dash: one continuous page (2026-12-14)
- `/` is now one page: Home, Monitoring, Storage, Network, CS2, Desktop as sections (`index.html`, `sec-*.js`, `pages.css`). Rail/tab/category clicks only scroll (eased, `D.go` / `D.scrollTo` in `shell.js`). Settings stays its own page.
- Old `/monitoring /storage /network /cs2 /desktop` redirect (302) to `/#name`. Old html files deleted.
- Desktop: wide main column + side column of live panels; phone (<=720 px): one stack. Focus/Grid layout setting removed (settings schema unchanged).
- Polls pause when their section is more than a screen away (`D.poll(fn, ms, 'section')`).
- Icons/fonts/maps cached 30 days (`Cache-Control` in `server.py`); everything else `no-cache`.
- Deploy: scp `server.py` + `static/*` to `~/docker/dash`, `sudo docker compose restart dash`.
- Terminal inside the dash (2026-12-14): Desktop section's Terminal button opens an iframe on `/term/`. `dash.conf` has a `location /term/` (Authentik auth, rewrite to the same ttyd on 127.0.0.1:7681) so it shares the dash origin/cookie (term.lab in an iframe is cross-site and Authentik's login page sends X-Frame-Options DENY). Backup `~/backups/dash.conf.bak-2026-12-14`. "Pop out" still opens term.lab.
- Dash Settings page (2026-12-14): desktop three-column layout (Appearance | Home widgets | Home layout + Backup) with the Apps list full width below; phone stays one column. Pin stars are plain 30 px stars without the circle. Layout only, schema unchanged. Dash is now served at home.lab (dash.lab redirects).

## Prowlarr login (2026-12-14)
- Prowlarr's own Forms login (unknown password) replaced by `AuthenticationMethod=External` in `/srv/arr/prowlarr/config.xml`; access is only through Authentik at prowlarr.lab (port bound to 127.0.0.1). Backup `~/backups/prowlarr-config.xml.bak-2026-12-14` on the NUC. Prowlarr has no indexers yet and is linked to Sonarr and Radarr.

## Prowlarr indexers + FlareSolverr (2026-12-14)
- `flaresolverr` container added to `~/docker/arr/compose.yaml` (127.0.0.1:8191, backup `~/backups/arr-compose.yaml.bak-2026-12-14`). Prowlarr has an indexer proxy "FlareSolverr" (http://flaresolverr:8191/, 120 s timeout) applied to indexers with tag `flaresolverr` (EZTV, 1337x).
- Public indexers added: EZTV, Nyaa.si, YTS, The Pirate Bay, 1337x. They sync to Sonarr and Radarr through Prowlarr's Apps.

## arr stack tuning (2026-12-14)
- Recyclarr 9 (image `ghcr.io/recyclarr/recyclarr:9`, run on demand, not a service): config + secrets in `/srv/arr/recyclarr` (`configs/hd-bluray-web.yml` for Radarr, `configs/sonarr-web-1080p.yml` for Sonarr, `secrets.yml` mode 600 with both API keys). Run: `sudo docker run --rm --user 1000:1000 --network arr -e HOME=/config -v /srv/arr/recyclarr:/config ghcr.io/recyclarr/recyclarr:9 recyclarr sync` (add `--preview` to dry-run). Re-run now and then to pick up TRaSH guide updates.
- Result: TRaSH profiles "HD Bluray + WEB" (Radarr, id 7) and "WEB-1080p" (Sonarr, id 7), custom formats scored, quality sizes (Bluray-1080p min about 50 MB/min), AV1 scored -10000 (blocked: the NUC cannot transcode AV1), x265 HD penalised (Golden Rule HD, x264 preferred). Seerr defaults changed to these profiles (`/srv/seerr/config/settings.json`, backup `~/backups/seerr-settings.json.bak-2026-12-14`). Old profiles (HD-1080p etc.) remain; Stalker (1979) still uses the old one.
- Prowlarr: minimum seeders 3 on all five indexers (synced to Sonarr/Radarr).
- Jellyfin instant refresh: API key "Arr" inserted into `/srv/jellyfin/config/data/jellyfin.db` table ApiKeys (the UI could not be used; Jellyfin restarted once to load it; DB backup `~/backups/jellyfin.db.bak-2026-12-14`). Sonarr and Radarr each have a "Jellyfin" notification (host 192.168.1.10:8096, on import/upgrade/rename/delete, update library). This Jellyfin accepts API keys only in the `Authorization: MediaBrowser Token="..."` header, not `X-Emby-Token`.
- Backups of the arr DBs before the change: `~/backups/arr-2026-12-14-pre-recyclarr/`.
- Download test script: `~/bin/dltest.py` (NIC rate + Sonarr/Radarr queue). Test result: Stalker (1979) 2.9 GB in 7.8 min, 50 Mbit/s (slow swarm), full request-to-folder chain worked.
- Jellyfin notification path mapping (needed: Jellyfin sees different paths): Radarr `/data/media/movies/` -> `/home/user/Downloads/movie/`, Sonarr `/data/media/tv/` -> `/home/user/Videos/TV/` (mapFrom/mapTo). Verified with POST /Library/Media/Updated (204) and Stalker is listed in Jellyfin.
- Profile check (dry, nothing grabbed): for Oppenheimer, Dune 2 and Inception, 5-13 % of public-tracker releases pass the new profile. Rejected: x265 HD, LQ (this includes YTS releases, so YTS is mostly unused now), 2160p, cam/telesync, releases under the size floor. Popular titles still get well-seeded releases (Dune 2: 362 seeders); rare or old titles may find nothing. To loosen: un-exclude in the Recyclarr configs (LQ, x265) or lower the size floors in Radarr/Sonarr quality settings, then run sync.
- Second profile "Efficient 1080p" (id 8 in both Radarr and Sonarr, created via API as a copy of HD-1080p, NOT managed by Recyclarr): allows 720p + 1080p, no Remux, no upgrades, AV1/BR-DISK/3D -10000, x265 (HD) +100, no size floors, YTS allowed. Seerr lists it next to the default (profile 7, strict TRaSH) in the request dialog under Advanced (admin account `user` has the permission). Recyclarr sync leaves it alone.

## 2026-12-14: review, HDD backup copy, waste removed
- NUC review: 6 of 24 GB RAM used; CPU (4 threads) is the tight resource. Full notes in the homelab repo `docs/homenuc.md`.
- `homenuc-backup` now also runs `restic copy` into `/data/backups/restic` (USB HDD) and prunes it. The desktop pull to `/mnt/backup` still exists, so no third copy is needed.
- Removed: cadvisor, Portainer, their Kuma monitors. (Homepage and `homepage-dockerproxy` were retired later the same day; Kuma now uses `dash-dockerproxy-ro`, see "Homelab picks applied".)

## Dashboard phone controls (2026-12-14)
- The dashboard lives at `https://home.lab` (dash.lab only redirects). iPhone install: Safari -> Share -> Add to Home Screen. Needs the lab CA trusted (`http://home.lab/lab-ca.crt`, then Settings > General > About > Certificate Trust Settings) and, off Wi-Fi, Tailscale on with "Use Tailscale DNS".
- Phone changes: bottom bar = Home / Monitor / Desktop / Storage / More; one smart Wake or Shut down button (shutdown asks to confirm); Desktop page shows only the action that applies; 16 px inputs (no iOS focus zoom); 44 px+ tap targets; pull-down-to-refresh in the installed app; dismissible "Install on iPhone" hint on home (iOS Safari only) and a card in Settings; keyboard hints hidden on touch.
- Files: `static/{index.html,settings.html,home.js,shell.js,shell.css,sec-desktop.js}`. Backup of the previous static on the NUC: `~/docker/dash/static.bak-phone-2026-12-14`. Repo change uncommitted. Real install on the iPhone untested.

### Authentik: longer app cookies (2026-12-14, late)
- All 17 proxy (forward auth) providers: `access_token_validity` hours=1 -> days=30, set in the DB via `ak shell` (not in the blueprint, same as the 30-day login session). Reason: the per-app cookie expired hourly, which bounced the iPhone through auth.lab and broke the dash's background requests until a reload. Undo: `ProxyProvider.objects.update(access_token_validity="hours=1")`.
- Apps with their own login (Jellyfin, Immich, Vaultwarden, Jellyseerr, ntfy, audiobooks) are not covered by Authentik; their iPhone apps remember the login themselves.
- Passkey login (2026-12-14): identification stage `default-authentication-identification` now has `webauthn_stage` = `default-authentication-mfa-validation` (login page offers a passkey), and the WebAuthn setup stage requires a discoverable key + user verification (Face ID). DB only, not in the blueprint. Enroll per device at https://auth.lab/if/user/#/settings -> MFA Devices -> Enroll -> WebAuthn. Login page returns a passkey challenge (checked); real iPhone enrolment untested. Undo: set `webauthn_stage=None` on the identification stage.

## Homelab picks applied (2026-12-14, night)
From the "Homelab ideas picks" sheet. New services all sit behind Authentik (admins group), are in the backup (`/srv/bazarr/config`, `/srv/cleanuparr/config`, `/srv/changedetection/data`), have Kuma backend + gate monitors (ids 46-51) and dash tiles.
- **Bazarr** `subs.lab` (`~/docker/bazarr`, 127.0.0.1:6767, network `arr`, `/data` mounted). Sonarr + Radarr linked by container name; providers embeddedsubtitles, podnapisi, gestdown, yifysubtitles, tvsubtitles (no OpenSubtitles.com: needs an account). Language profile 1 "English + Lithuanian", default for new series and movies.
- **Cleanuparr** `cleanuparr.lab` (`~/docker/cleanuparr`, 127.0.0.1:11011, networks `arr` + `ntfy_default`). Own login in `.env` (600) but skipped for local/private addresses (setting disableAuthForLocalAddresses; tested: any container on the `arr` network reaches it without login, the host port is 127.0.0.1 only, and the public path goes through Authentik). Trusted networks also list 172.29.0.1/32 and 172.25.0.1/32. Linked: qBittorrent, Sonarr, Radarr. **DRY RUN OFF since 2026-12-15 22:32** (flag is general_configs.dry_run in /srv/cleanuparr/config/cleanuparr.db; backup ~/backups/cleanuparr.db.bak-2026-12-15; it now really removes stuck/failed downloads). Queue cleaner every 10 min: failed import 3 strikes (pattern mode Exclude), metadata 6, errored 3, stall rule "Stalled, no progress" 6 strikes public torrents only. Malware blocker left off for now (enable in the UI once dry-run logs look sane). ntfy only on "queue item deleted".
- **changedetection.io** `stebeti.lab`, dash name "Price watch" (`~/docker/changedetection`, 127.0.0.1:5005, plain fetcher, no browser). Default watches removed, one example (Firefox version on archlinux.org). Notifications `ntfy://ntfy:80/<ntfy-topic>` (test delivered).
- **Seerr -> ntfy**: Seerr joined `ntfy_default` (compose backup `.bak-2026-12-14`); ntfy agent http://ntfy:80, topic <ntfy-topic>, events approved, auto-approved, available, failed (types 156). Test delivered. "Available" needs Jellyfin to scan the item.
- **Restore test** `homenuc-restore-test` (`/usr/local/bin` + `.service/.timer`): first Saturday of the month ~11:00. Restores the newest Vaultwarden `db_*.sqlite3` (integrity_check), 3 random files from the oldest snapshot, one file from the USB HDD repo, all with `restic restore --verify`, into /var/tmp (deleted after). Pass -> ntfy normal; fail -> notify-failure. First run passed 2026-12-14.
- **Watchdog**: `/etc/systemd/system.conf.d/10-watchdog.conf` RuntimeWatchdogSec=30s (iTCO_wdt). A hard hang reboots the NUC. Not hang-tested. Undo: delete the file, `sudo systemctl daemon-reexec`.
- **Siri status**: `desktop.lab/summary` (basic auth, same as the wake panel) returns 3 plain lines: desktop on/off, Sonarr+Radarr queue count, free space on /data and /. Code in `~/desktop-control/server.py` (backup `.bak-2026-12-14`).
- **Exit node**: `sudo tailscale set --advertise-exit-node` (subnet route kept). Needs approval in the Tailscale admin console (Machines > homenuc > Edit route settings > Use as exit node).
- **Homepage retired**: Kuma `docker_host` 1 now `http://dash-dockerproxy-ro:2375`, Kuma joined `dash_default` instead of `homepage_default` (kuma.db backup `/srv/kuma/kuma.db.bak-2026-12-14-homepage`). `docker compose down` in `~/docker/homepage` (folder archive `~/homepage-retired-2026-12-14.tgz`); removed from autoupdate SAFE list and dash `protected`. `/srv/homepage` stays in the backup; the Authentik `home-provider` stays (it guards dash at home.lab).
- **Passkeys**: already set up earlier today (see "Authentik: longer app cookies"). A duplicate "passkey-login" flow added tonight was removed again. 
- **BIOS**: NUC8i3BEK, board NUC8BEB, BIOS `BECFL357.86A.0089.2021.0621.1343` (2021-06-21). Desktop sticky reminder added.

### BIOS update checklist (at the NUC)
(Checked 2026-12-14: newer BIOS exists, 0098 dated 2026-04-10 on the ASUS NUC support page; the installed one is 0089.)
1. Download the newest NUC8BE BIOS (`.bio` file, "F7 / recovery" package) from the ASUS NUC support page for NUC8i3BEK; check the release notes say it is newer than 0089.
2. Copy the `.bio` to a FAT32 USB stick (root folder).
3. Stop the media services first (`lab` or `sudo docker compose stop` in jellyfin/arr), then `sudo poweroff`.
4. Plug in the stick, power on, press **F7** at the logo, pick the file. Do not cut power during the flash.
5. After the reboot, enter BIOS (F2): check boot order (NVMe first), "Power > After power failure: Power on", Wake-on-LAN setting, and that the watchdog/TCO is not disabled.
6. Back in Debian: `cat /sys/class/dmi/id/bios_version`, `lab status`, check Kuma is all green.

### Friend share (prepared, not applied)
Share homenuc from the Tailscale admin (Machines > homenuc > Share) with the friend, then add to the policy file:
```
"grants": [{"src": ["autogroup:shared"], "dst": ["tag:homenuc"], "ip": ["tcp:8096"]}],
"tests":  [{"src": "<friend-email>", "accept": ["tag:homenuc:8096"], "deny": ["tag:homenuc:22", "tag:homenuc:443", "tag:homenuc:445"]}]
```
(If homenuc has no tag, use its Tailscale IP 100.64.0.1 as dst.) The friend opens http://100.64.0.1:8096 in the Jellyfin app with their own Jellyfin user.

- **Readable alerts (2026-12-14):** every ntfy message is now "short plain summary on line 1, details after a blank line"; titles no longer carry the `homelab:` prefix. Senders changed (NUC `/usr/local/bin`: notify-failure, container-restart-watch, crash-trail-boot, homenuc-restore-test, homelab-autoupdate). Grafana contact point uses the custom ntfy template `~/docker/ntfy/templates/grafana-short.yml` (`?template=grafana-short`; backup `ntfy.yml.bak-2026-12-14b`); Diun uses `DIUN_NOTIF_NTFY_TEMPLATETITLE/BODY` ("Update available: <image>"). Desktop `lab-alerts-listen` pops title + one line and adds a **Details** button (click the popup) that shows the full text; the iPhone banner shows the same first line, tap opens the whole message. Undo Grafana: restore `ntfy.yml.bak-2026-12-14b` and restart grafana. Repo copies in ~/Projects/homelab (uncommitted).

## Torrent hand-off (desktop -> NUC) — 2026-12-15
- `~/.local/bin/torrent-pick` is the default handler for `magnet:` links and `.torrent` files (`~/.local/share/applications/torrent-pick.desktop`, set with `xdg-mime`).
- Click a link -> rofi menu: Desktop (KTorrent) or NUC + type (Audiobook, Movie, TV show, Music, Podcast, Other).
- NUC route: SSH to user@192.168.1.10, then qBittorrent API on NUC `127.0.0.1:8085` (login = samba password file read on the NUC, never leaves it). No SSO or config change needed.
- Type sets a qBittorrent category + save path: audiobooks -> /data/media/audiobooks, manual-movie -> /data/media/movies, manual-tv -> /data/media/tv, manual-music -> /data/media/music, podcasts -> /data/media/podcasts, manual -> /data/torrents/manual.
- Sorting is by the user's pick, not auto-detected. Files land in the media folder under the torrent's own name (no Sonarr/Radarr renaming); Jellyfin/ABS pick them up on their next scan. Seeding stays in place (no hardlink move).
- Tested with stubbed rofi: magnet and .torrent both added with the right save path, test torrents removed. Real rofi popup not shown on screen.

## Deep audit — 2026-12-15 (read-only; nothing changed on the NUC)
Scope: hardware, OS, 42 containers, 33 *.lab sites, backups, security. Results:
- **Healthy:** 42/42 containers up, 47/47 Kuma monitors up, all certs valid (server cert expires 2027-12-14, CA 2036), NVMe SMART ok (3% used), HDD SMART ok (0 bad sectors), 915 Mbit/s LAN, package power 2.5 W idle, no failed units, key-only SSH, secrets files 600.
- **Dec 14 unclean shutdown:** user-caused (power), not a fault. During the Immich photo import the CPU sat at 99% and 75-90 C for ~12 min; normal for 4 threads, but it is the tight resource (RAM is not).
- **HDD extended self-test never completed** (two earlier runs "Aborted by host"; earlier notes saying it passed were wrong). Restarted 2026-12-15, due ~03:45; check with `sudo smartctl -d sat -l selftest /dev/sda`.
- **Photos:** nearly all 4,298 Immich assets were uploaded Dec 13-14; the Dec 14 03:31 snapshot (2 GB) predates them. First full copy is the 03:38 run on Dec 15. Re-check snapshots before deleting anything from the phone.
- **ufw cannot filter tailscale0:** Tailscale's `ts-input` chain accepts that interface before ufw. The real boundary is the Tailscale ACL; remove stale devices (<old-device-1>, <old-device-2>, <old-device-3>).
- **Open findings (not fixed):** tailnet-dns CoreDNS returns SERVFAIL for HTTPS (type 65) lookups that iOS sends (Pi-hole is fine); exit node advertised but not approved; intel-microcode not installed (0xea running, Debian trixie ships 0xf6; needs non-free-firmware in apt sources) and i915 DMC firmware missing (`firmware-intel-graphics` 20250410-2 contains `kbl_dmc_ver1_04.bin`); tailscale 1.106.4 -> .5 pending; Vaultwarden push is off (iPhone Bitwarden does not live-sync); BBR available but off; Grafana image is 6 months old.
- **Not tested:** Wake-on-LAN, iPhone off-LAN use, Grafana/Scrutiny alert path, BIOS 0098 claim.
- Options/iPhone picks sheet: pending (candidate projects checked on GitHub 2026-12-15: all active, none archived).

## Projects moved to the NUC — 2026-12-15
- Cloned into `~/Projects` on the NUC: ActiLock (branch reminders-encouragement-unified-settings), claude-setup, fling, homelab-share (remote homelab-public), hyprland-setup (branch desktop-session-2026-10-20), listings, skelbiu-dark (new private repo <user>/skelbiu-dark).
- Each repo has its own write deploy key on GitHub (title `nuc-<date>`), private key `~/.ssh/deploy_<repo>` on the NUC, alias `Host gh-<repo>` in `~/.ssh/config`; remotes use `git@gh-<repo>:<user>/<repo>.git`. Revoke: GitHub repo -> Settings -> Deploy keys.
- Still desktop-only (list in `host/nuc/claude-term/desktop-only.txt`): claudelog, cs2-dash, hs-unify, minion-launcher, password-vault, steam-hub, homepi, nuc.
- Not moved: uncommitted `.orig` files in hyprland-setup; ActiLock's 591 MB untracked build files.

## Sync ideas (asked 2026-12-15, none built, all unverified)
Calendar+contacts (Radicale/Baikal, iPhone native), Syncthing (files; iPhone needs Möbius Sync), Atuin server (fish history), FreshRSS/Miniflux, Karakeep, Paperless-ngx, Navidrome, Fling/ntfy shortcut for clipboard. Already synced: Vaultwarden, notes, Immich, Jellyfin, Audiobookshelf.

## claude.lab GUI rework (2026-12-15)
- `host/nuc/claude-term/index.html` (live copy `~/.local/share/claude-projects/index.html`, backup `.bak-2026-12-15`): on desktop (width >= 900px, mouse) a left sidebar lists projects with state dots (needs you / working / idle first) and the current project's recent chats, terminal fills the middle; no key bar. On touch devices: swipe sends tmux mouse-wheel sequences, outer page and iframe are scroll-locked, key bar (Esc, Tab, arrows, ^C, PgUp/PgDn, Enter), font 12px under 600px, view follows visualViewport (keyboard). Apple web-app meta tags added (Add to Home Screen opens full screen).
- iOS keyboard accessory bar (arrows + checkmark) is drawn by iOS and cannot be removed from a web page.
- Not tested in a real browser (no headless browser on the NUC).
- Several chats per project (2026-12-15): sidebar "+ New chat" (phone: "+ New chat" chip) opens `/p/<name>?w=N` -> tmux session `p-<name>+N` running a fresh `claude` in the same repo; main window stays `p-<name>`. `claude-session` takes a 3rd arg (slot), `claude-agent-state` keys state per window (`<name>+N.json` via `$TMUX_PANE`), `server.py` lists them as `extra` and has `POST /api/close` (x button, slots 2-99 only). Backups `*.bak-2026-12-15` next to the live files in `~/.local/share/claude-projects` and `~/.local/bin`. Task box on cards still targets the main window only. Tested server side (session listing, close, per-window state). The UI shipped with a JS syntax error that blanked the page; fixed later the same day (see the sign-in loop section below).
- Chats no longer reload the page (2026-12-15): `index.html` keeps one terminal iframe per chat window and switches by hiding/showing them (history.pushState), so "+ New chat", chips and sidebar links never trigger the browser "leave site?" prompt and every open terminal stays connected. Closing a chat removes its iframe. Opening a past chat (`?resume=`) replaces that window's iframe. Backup `index.html.bak-2026-12-15-c`.
- iPhone (2026-12-15): the Esc/Tab/arrows/PgUp key bar is gone (swipe still scrolls); the top chips list only running agents (a project that is not running is hidden unless you are viewing it) plus "+ New chat". The "All" arrow stays. Backup `index.html.bak-2026-12-15-d`.

## claude.lab sign-in loop fix + health check (2026-12-15)
- Lockout cause: after the GUI rework the page polls `/api/projects` every 4 s and loads the terminal iframe. When the Authentik session had expired, every background request got a 302 to `/outpost.goauthentik.io/start`; each start overwrote the outpost state cookie, so the real page's sign-in never completed (endless redirects on the iPhone, nothing visible).
- Fix 1, nginx (`docker/nginx/conf.d/claude.conf`): `map $http_sec_fetch_mode $claude_nonav`; in `@goauthentik_proxy_signin` non-navigation requests (fetch/websocket) get `401`, only page navigations may start a sign-in. Backups `~/docker/nginx/claude.conf.bak-2026-12-15` and `-b`.
- Fix 2, page (`host/nuc/claude-term/index.html`, backup `.bak-2026-12-15-b`): on 401 it stops polling and reloads the top-level page once; a second failure within 60 s shows an orange "Session expired - tap to sign in again" bar instead of looping. The terminal iframe is only given its `src` after a successful `/api/projects`.
- Check: `/usr/local/bin/claude-lab-check` (repo `host/nuc/claude-term/`, timer `claude-lab-check.timer` every 5 min, ntfy only on ok->fail and fail->ok). It tests services, helper API, ttyd, nginx sign-in redirect, that `/api/projects`, `/t/token`, `/t/ws` answer 401 to background requests, outpost reachability, live files == repo, and with `--deep` loads the page in headless Chrome (`zenika/alpine-chrome`) for JS errors. Verified it fails on the old config. Run it by hand after any claude.lab change.
- Not tested: a real browser with an expired session (simulated with a stub server in headless Chrome only).
- Update, same day: the blank "Pick a project from the sidebar" window was a different bug. Commit 0980f56 (several chats) merged two click handlers so `const c` was declared twice in one scope; the whole script failed to parse, so no sidebar, no cards, no terminal. Fixed (second variable renamed `cd`). The earlier 401/expiry fix above was still needed but was not this.
- `claude-lab-check --deep` is now a real render test: it serves the live page against the live API in headless Chrome with an error hook and requires no script error, a filled sidebar and project cards. Verified it fails when the bug is re-introduced. The 5-minute timer now runs it with `--deep`.
- Rule for claude.lab changes: deploy, then run `claude-lab-check --deep` (needs sudo only for the state file) before saying it works. The page script swallows errors in `load()`, so a broken page can look merely empty; the check is the authority. Alerts arrive on the ntfy topic as "claude.lab is broken" / "claude.lab is back".

## Backup fix, container stats, server alerts (2026-12-15)
- Backup: the 03:38 run saved its snapshot but `forget --prune` and the USB copy failed on a stale restic lock (an old root restic process from 2026-12-14 23:38). Removed with `restic unlock`. `homenuc-backup` now runs `restic unlock` first (only clears stale locks). Both backup services got `HOME=/root` and `XDG_CACHE_HOME=/var/cache/restic`: without a cache restic re-read every file ("no parent snapshot") and peaked at 10.6 GB RAM. Backups `*.bak-2026-12-15` next to the live files.
- Dash "Top containers": `server.py` `top_containers()` reads CPU and memory per container from Docker (`/containers/<n>/stats` via the read-only proxy), refreshed in the background every 30 s; no cAdvisor or Prometheus needed. Backups `server.py.bak-2026-12-15`/`-b`.
- Server alerts: `docker/monitoring/rules.yml` (6 rules: disk almost full / filling fast, low memory, busy CPU, too hot, stats collector down) mounted into Prometheus. No Alertmanager: `host/nuc/alerts/prom-alerts-ntfy` (timer, every minute, user user) reads firing alerts and posts to ntfy: title and one plain sentence first, technical numbers after a blank line (open the message in the ntfy app). Sends once, reminds every 12 h, says "Back to normal" when it clears; 10 minutes of Prometheus silence sends one "Monitoring stopped". State `~/.local/state/prom-alerts.json`. Prometheus was recreated to mount the rules file (backups `prometheus.yml.bak-2026-12-15`, `compose.yaml.bak-2026-12-15`).

## Work passwords into Vaultwarden (asked 2026-12-15, script written, not yet run)
- `host/windows/work-pw-merge.ps1` runs on the Windows PC: merges browser CSV exports (Chrome/Edge/Firefox) in one folder into `bitwarden-import.csv` with folder `WORK`; `-Wifi` adds saved Wi-Fi passwords. Import it in the Vaultwarden web vault (Tools > Import data > Bitwarden (csv)), then delete the plaintext CSVs. Unverified: not run on Windows yet.


## Picks round 4 applied (2026-12-15 evening)
- **Packages**: Debian had only the main component, so intel-microcode was missing. Added `non-free-firmware` to `/etc/apt/sources.list.d/debian.sources` (backup `~/backups/debian.sources.bak-2026-12-15`), installed intel-microcode 3.20260925.1 (loads at the next reboot, none done yet) and Tailscale 1.106.6.
- **tailnet-dns**: new `template IN HTTPS lab { rcode NOERROR }` in the Corefile (backup `~/backups/tailnet-dns.Corefile.bak-2026-12-15`). Type-65 lookups went from SERVFAIL to NOERROR; A/AAAA unchanged.
- **Cleanuparr malware blocker ON** for Sonarr and Radarr: standard Cleanuparr blacklist (raw GitHub URL), private torrents ignored and never deleted. Its built-in schedule was Quartz `0/5 * * * * ?` (every 5 s); set to `0 0/5 * ? * * *` (every 5 min). DB backup `~/backups/cleanuparr.db.bak-2026-12-15-malware`.
- **Paperless-ngx** `docs.lab` (`~/docker/paperless`, 127.0.0.1:8010, own postgres + redis, data in `/srv/paperless/{data,media,export,consume,pgdata,redis}`). Login `user`, password in `~/docker/paperless/.env` (600). OCR English + Lithuanian. Own login only, so the iPhone app works. Added `docs` to `~/ca/names.txt` and reissued the nginx certificate (old one `~/ca/lab.crt.bak-2026-12-15`). Backup: `paperless.sql.gz` dump + `/srv/paperless` (pgdata and redis excluded) in `homenuc-backup`; dash app tile (Files and passwords) and Kuma monitor 52. `consume/` is a watched drop folder.
- **Syncthing** (NUC side): apt 1.29.5, `syncthing@user` system unit, GUI 127.0.0.1:8384 only, global discovery/relays/NAT/telemetry off, ufw 22000/tcp from the LAN (the tailnet is already open). Folder `setup-docs` = `~/Documents/setup-docs`, send/receive, trashcan versioning 30 days. The desktop side and the device pairing wait for `pacman -S syncthing` on the desktop.
- **Vaultwarden push**: waits for the install id and key from bitwarden.com/host (user).
- Media backup: user kept Leave as is.

### Syncthing desktop side (2026-12-15)
Desktop: pacman syncthing 2.2.0, user service `systemctl --user enable --now syncthing`, GUI 127.0.0.1:8384, config `~/.local/state/syncthing/`. Global discovery, relays, NAT, local discovery and telemetry off. Paired directly with the NUC (192.168.1.10 and its Tailscale address); folder `setup-docs` = `~/Documents/setup-docs`, send/receive, trashcan versioning 30 days on both sides. Tested both ways. Desktop device ID: F4EFRU6-DEB6YYJ-KGNSBVQ-XN2CP6N-WBYKTCD-IKGZAYL-SXBOXAD-KEKMSAL.

### claude.lab status strip + New chat (2026-12-15)
- **Status strip** above each terminal shows what the CLI status line shows: model, effort, directory | CONTEXT bar and % | plan usage 5h and 7d with reset times (green to yellow to red, browser-local times). Sidebar items and cards show the context %, the sidebar footer shows 5h/7d.
- Data path: `~/.claude/statusline.sh` (same script as the desktop) writes one line per tmux pane to `~/.claude/state/web/<pane id>` only when something changed and only if that folder exists (NUC only; no-op on the desktop). `claude-projects` (`server.py`) maps pane to `p-<project>[+N]` through `tmux list-panes`, adds it to `/api/projects` as `status` per window and `usage` globally (from `~/.claude/state/usage-shared`), and deletes files of panes that no longer exist.
- Single status line (2026-12-16): inside a claude.lab tmux window the CLI status line prints nothing (`statusline.sh` exits after writing the pane file when `$TMUX_PANE` is set and `~/.claude/state/web` exists), so only the web strip on top shows. Desktop and non-tmux sessions are unchanged. Backup `~/.claude/statusline.sh.bak-2026-12-16`.
- Plan usage is account-wide but the NUC only learns it from the sessions it runs; before the first reply in a NUC chat the 5h value can be empty.
- **New chat**: primary `+ New chat` button in the sidebar and in the terminal header, and on every project card. It opens a fresh window `p-<project>+N` (next free N). Fixed: from the All-projects page it now loads the project page instead of doing nothing.
- Deployed: `~/.local/share/claude-projects/{server.py,index.html}` (backups `*.bak-2026-12-15-status`), repo copy in `host/nuc/claude-term/`, `statusline.sh` backup `~/.claude/statusline.sh.bak-2026-12-15-status`. Restart after server.py edits: `sudo systemctl restart claude-projects`; index.html needs no restart.
- Test instance recipe: env `CLAUDE_PROJECTS_PORT`, `CLAUDE_TMUX_SOCKET`, `CLAUDE_WEB_STATE`, `CLAUDE_USAGE_FILE` let a second server run on its own port and tmux socket without touching the real one.

### claude.lab landing page = new chat (2026-12-15)
- `/` (no project open) is now a chat starter: Notes list in the middle at 50% opacity, a project picker ("New chat in") and a message box with Send at the bottom (Enter sends, Shift+Enter new line). Sidebar unchanged. Phones keep the project card list.
- Send calls `POST /api/newchat {project, text}`: starts `claude "<text>"` in tmux `p-<project>` (or the next free `p-<project>+N` if one is already running) and opens that window. Needs the project's folder trust accepted once, same as the task box. The text is passed as an argument, never through a shell string.
- Notes = `~/Projects/homelab/docs/next-up.md` (also synced to the desktop): 7 numbered lines `N. **Title** - detail`, most important first, read on every refresh. Claude rewrites it whenever the user asks to document everything (rule in both CLAUDE.md files).
- Deployed copies and backups: `~/.local/share/claude-projects/{server.py,index.html}` + `.bak-2026-12-15-landing`; repo copy in `host/nuc/claude-term/`. server.py change needs `sudo systemctl restart claude-projects`; edits to next-up.md need nothing.

### claude.lab chat view (2026-12-16)
- Each window now opens as a chat (messages in bubbles, one grey line per tool call, a message box at the bottom) instead of the terminal. A `Terminal` / `Chat` button in the header switches; the choice is remembered in the browser. Needed for permission prompts and choices: the page shows "waiting for an answer, press Terminal" when the agent is in the `needs` state.
- History: read from the Claude session transcript (`~/.claude/projects/-home-user-Projects-<project>/<id>.jsonl`), so reopening a project or a chat from the sidebar shows the whole earlier conversation. Sending into a window with no running agent starts `claude --resume <id> "<text>"` in tmux, so it continues where it left off. `+ New chat` still starts a fresh one.
- Plumbing: `statusline.sh` now writes `transcript_path` as a 9th field in `~/.claude/state/web/<pane>` (that maps window to its exact transcript; backup `statusline.sh.bak-2026-12-16`). `claude-projects` gained `GET /api/chat?project=&w=&resume=` and `/api/task` takes `slot` and `resume`. Thinking blocks and tool output are not shown. Last 400 messages. Page polls every 2.5 s.
- Deployed `~/.local/share/claude-projects/{server.py,index.html}` (backups `*.bak-2026-12-16-chat`), repo copy in `host/nuc/claude-term/`.
- Fix 2026-12-16: a window whose statusline reports a transcript that does not exist yet (fresh chat) now shows empty instead of falling back to the project's newest chat, which was another window's conversation.

### claude.lab token use (2026-12-16)
- The chat view and project list only read local files (`/api/chat` reads the session transcript, `/api/projects` reads hook/statusline state). They never call the model. Tokens are spent only by the `claude` process in tmux, and only after a message is sent through `/api/task` or typed in the terminal. `claude-lab-check` (5 min timer) makes no model calls either.
- Change: page polling now pauses while the browser tab is hidden. Chat poll is 2.5 s while Claude is working, 8 s when idle; project list 6 s inside a project, 4 s on the landing page. Refreshes at once when the tab is shown again.
- A running agent keeps working in tmux after the browser is closed (by design); to stop spending, press Esc in the terminal view or close the window with the X in the list.
- Deployed `index.html` (backup `index.html.bak-2026-12-16` next to it); `claude-lab-check` probe updated to the new load line. Check: OK.
- Links in the chat view (2026-12-16): bare https:// URLs and [text](url) now render as real links that open in a new tab (code blocks excluded). Deployed index.html, no restart.

### claude.lab picks, batch 1 (2026-12-16): never lose a message
- Outbox: every message sent through `/api/task` or `/api/newchat` is appended to `~/.local/share/claude-projects/outbox.jsonl` before delivery, then a `sent` or `failed` line. Failed ones show above the message box ("Not delivered", put back in the box or dismiss). The box text is also kept as a draft per chat in the browser.
- Stop button (visible while Claude works) sends Escape via the new `POST /api/key` (whitelist: Escape, BTab, Up, Down, Enter, digits 1-6). `POST /api/cmd` (whitelist: `/model X`, `/effort X`, `/compact`, `/clear`, only when idle) is for the header controls.
- Chat text now renders headings, lists, tables, italics; Copy button on every message and code block.
- Dropped: queued-messages count (Claude gives no reliable signal for it).
- Mechanisms tested in a throwaway tmux session first: `/model` and `/effort` work in a running window but SAVE AS GLOBAL DEFAULT (my test changed `~/.claude/settings.json` and was reverted, backup `settings.json.bak-2026-12-16-mech`). Shift+Tab cycles auto, manual, accept edits. Permission prompts are a numbered menu answered by the digit key. `/fast` only exists for Opus with usage credits and there is no thinking toggle, so those two picks are dropped.
- Backups `server.py.bak-2026-12-16-b1`, `index.html.bak-2026-12-16-b1`. `claude-lab-check --deep` passes.

### claude.lab picks, batch 2 (2026-12-16): header controls
- In the status strip: click the model or effort to pick one (sends `/model X` / `/effort X` to the window through `POST /api/cmd`, only when idle; both also become Claude's global default). Click the mode badge (auto / ask / accept edits) to switch permission mode (`POST /api/mode` presses Shift+Tab until the pane footer shows the wanted mode). Click CONTEXT for a slider that writes `modelSettings.<model-id>.autoCompactWindow` in `~/.claude/settings.json` (backup `settings.json.bak-2026-12-16-ui`, atomic write, other keys untouched; applies to chats started afterwards) plus Compact now (`/compact`).
- "Defaults" button: per-project model, effort and permission mode in `~/.local/share/claude-projects/defaults.json`; new and resumed chats started from the page get `--model/--effort/--permission-mode` from it.
- Plan mode is not offered in the badge (it is entered with /plan in the chat). Fast-mode and thinking toggles dropped (see batch 1).
- Backups `server.py.bak-2026-12-16-b2`, `index.html.bak-2026-12-16-b2`.

### claude.lab picks, batch 3 (2026-12-16): sidebar
- Each chat in the sidebar has a "..." menu: Rename, Pin to top, Move up/down (pinned), Archive, Delete. Names, pins, archive flags and order live in `~/.local/share/claude-projects/names.json` keyed by session id (atomic writes under a lock). Names show in the sidebar, the cards, the header and the tab title; windows show their chat's name instead of "chat N". Pinned chats show for every project; pinned rows can be dragged to reorder (desktop; the menu's Move up/down works on the phone).
- Archive hides a chat from lists; "Search chats" (sidebar) searches titles and the text of every transcript of every project, archived included, and has a Restore button.
- Delete moves the transcript to `~/.local/share/claude-projects/trash/<project>/` (purged after 30 days) and refuses while the chat is open in a window.
- API: `POST /api/chatmeta`, `/api/chatorder`, `/api/chatdelete`; `GET /api/search?q=`, `/api/chats?project=`.
- Backups `server.py.bak-2026-12-16-b3`, `index.html.bak-2026-12-16-b3`.

### claude.lab picks, batch 4 (2026-12-16): answer prompts, slash menu, edit
- When a window is in state "needs", the chat view asks `GET /api/ask`, which reads the tmux pane (`capture-pane`) and parses the numbered menu (permission prompt "Do you want to proceed?", choice lists). The question, the command detail and one button per option appear above the message box; a click sends that digit via `POST /api/key`. A Cancel button sends Escape. If no menu is found the old hint (use Terminal) shows. Parser tested on a synthetic pane in a throwaway tmux; not yet on a live permission prompt in the browser.
- Typing `/` in the message box opens a command menu (built-in list plus `~/.claude/commands`, project commands and skills from `GET /api/slash`); arrows, Tab or Enter pick, Esc closes.
- "Edit" on the last user message puts its text back in the box. It is sent as a new message: Claude Code has no safe remote rewind, so this does not undo the earlier turn.
- Backups `server.py.bak-2026-12-16-b4`, `index.html.bak-2026-12-16-b4`.

### claude.lab picks, batch 5 (2026-12-16): attach, git, tools, PWA, ntfy
- Attach button (also paste and drag-drop) uploads to `<project>/.claude-uploads/` through `POST /api/upload` (own 15 MB limit, CSRF checked, `.claude-uploads/` added to the repo's `.git/info/exclude`) and puts `@<path>` in the message box.
- Git button: branch, changed files, last commits, Show diff, Commit all (message required; Co-Authored-By lines are stripped; uses the repo's configured identity) and Push (asks first). `POST /api/gitcommit`, `/api/gitpush`, same CSRF check as the other POSTs.
- Tools button: read-only list of MCP servers (names and types only, never commands or env), skills and hooks. Enable/disable was dropped: settings.json only has a switch for all hooks, and turning that off would stop the agent-state reporting.
- PWA: `manifest.webmanifest`, icons in `host/nuc/claude-term/static/`, served by the helper; `claude.conf` has a public location for just those four files (backup `claude.conf.bak-2026-12-16`; nginx -t then reload inside the container). On the iPhone use Share, Add to Home Screen.
- ntfy: a background thread in the helper pushes "Claude is waiting" when a window has been in state needs for 5 minutes and "Claude finished" after a task that ran 5+ minutes, each with an Open action to `https://claude.lab/p/<project>?w=N`. Topic read from `~/docker/ntfy/topic.txt` server-side. `CLAUDE_NO_WATCHER=1` disables it (test instances).
- Not built: approve/decline from the ntfy notification itself (needs a token endpoint outside Authentik; waiting for the owner's decision).
- Backups `server.py.bak-2026-12-16-b5`, `index.html.bak-2026-12-16-b5`.

### claude.lab: approve/decline from the ntfy push (2026-12-16)
- The 5-minute "Claude is waiting" push now carries Yes and No buttons (ntfy `http` actions, POST) when the open prompt is a plain yes/no menu (first option starts with "Yes" and one starts with "No"). Yes presses `1` (the plain yes, never "always"); No presses Escape. Choice lists and other questions get only the Open link.
- Mechanism: the watcher makes a random 192-bit token per window (in memory, 30 minutes, one live token per window) and the buttons POST `https://claude.lab/a/<token>/yes|no`. The helper consumes the token on first use and re-checks that the same prompt (state `needs`, same timestamp) is still open and still a yes/no menu; otherwise it answers 409/404 and presses nothing.
- nginx `claude.conf` (backup `.bak-2026-12-16-b2`) has a location exempt from Authentik for exactly `^/a/<20-64 token chars>/(yes|no)$`, POST only (GET gives 403). Anything else still goes through sign-in. The URL is reachable wherever claude.lab is (tailnet), the token is the only secret and appears only in the push; a restart of claude-projects invalidates open tokens.
- Tested: approve logic with patched state (single use, stale prompt, non-yes/no, expiry, malformed token) and the nginx route (POST bad token 404, GET 403). Not tested: a real push with buttons on the iPhone.
- Backup `server.py.bak-2026-12-16-b6`.

### claude.lab dropdown polish (2026-12-16)
- Model list shows versions (Opus 5.5, Sonnet 5.5, Haiku 5.5, Fable 5.2); explanatory notes and tooltips removed from the model, effort, mode and context controls; popups are compact (no fixed minimum width, tighter padding); wider gap between model, effort and directory in the status strip. Backup `index.html.bak-2026-12-16-b7`.

### claude.lab icon (2026-12-16)
Icon "Peek" (picked from the 10-option sheet): Claude starburst (#d97757) in front of a warm-grey mackerel tabby (modelled on the user's cat: M forehead, yellow-green eyes, dark-tipped ringed tail) that peeks over the top-left, paws at the bottom and a ringed tail on the right (`static/icon.svg`; PNGs 192/512/180 rendered from it with headless Chrome). Used as: browser/Zen tab favicon (`/icon.svg` + `/icon-192.png`), top-left brand in the page headers and chat sidebar, PWA/iPhone app icon (manifest, apple-touch-icon), and a ~0.75 s splash overlay on load (fades out, inline in `index.html`). `/icon.svg` added to the public PWA regex in `claude.conf` and to the static map in `server.py`. Existing iPhone installs keep the old icon until the app is removed and re-added; Zen may cache the old tab icon until a hard reload.

### claude.lab pasted images (2026-12-16)
Pasting (Ctrl+V), dropping or attaching an image now shows a thumbnail chip with a remove button above the message box instead of writing `@/path` into the text. The `@path` is added only when the message is sent (send works with images alone). In the chat history the path shows as `[attached: file]`.
- 2026-12-16: claude.lab has no browser pop-ups (prompt/confirm/alert) any more. A left click on the chat/window that is already open (sidebar entry) turns its name into a text box in place (Enter saves, Esc cancels, empty = automatic title); the ⋯ menu Rename does the same. Confirmations are two-step buttons: first click changes the label ("Stop?", "Click again to push", "Click again: move to trash"), second click within 4 s confirms. The page does not refresh while a box or armed button is open. Backup `index.html.bak-2026-12-16e`.

### New icon everywhere (2026-12-16)
Dash tile `static/icons/claude.png` (live + repo) replaced with the Peek-tabby icon (256 px, transparent corners). Authentik app "Claude (NUC)" now has `meta_icon: https://claude.lab/icon-192.png` in `lab.yaml` (applied with `ak apply_blueprint`; backup `lab.yaml.bak-2026-12-16`). The claude.lab page itself already used it (favicon, header, splash, manifest, apple-touch-icon).

- claude.lab new chat row (2026-12-16): clicking "+ New chat" adds a "New chat" row in the sidebar at once (client-side pending entry, dropped when the server lists the slot or after 60 s), styled like the other chat rows (13px, same padding). Unnamed extra windows show "New chat" instead of "chat N" until the first prompt gives them a name. `host/nuc/claude-term/index.html`, backup `.bak-2026-12-16-newchat`.
- claude.lab usage rows (2026-12-16): the 5h and 7d usage now sit at the bottom of the sidebar as two stacked rows (chat-row height, reset time right-aligned) and are gone from the terminal status bar. Backup `index.html.bak-2026-12-16-useside`.
- claude.lab collapsible projects (2026-12-16): each project row in the sidebar has a chevron that folds/unfolds its windows and chats; "Collapse all / Expand all" next to the Projects label. State is per browser (localStorage `sidecol`). Default: projects that are not running start folded, the open project is always unfolded, and opening a project unfolds it. Backup `index.html.bak-2026-12-16-collapse`.
- claude.lab chat layout and sidebar (2026-12-16): chat column widened to 1100px; Claude answers sit at the left edge (max 760px), your messages at the right; gap between messages 16px and 20px more where the speaker changes. A folded project row shows a chat-count badge. Clicking another project in the sidebar reopens the window/chat last open there (localStorage `lastopen`, only if it still exists). Backup `index.html.bak-2026-12-16-spacing`.
- claude.lab input bar (2026-12-16): Attach / Stop / Send are icon buttons (paperclip, stop square, paper plane, 40px, with tooltips and aria-labels). The message list ends with 28px of empty space, the input bar is flex:none above it with its own top margin and a soft shadow, so messages never sit behind it. Backup `index.html.bak-2026-12-16-icons`.

### claude.lab harness features (2026-12-16)
Chosen from a comparison of Claude Code, Codex, OpenCode, Cline, Omnara, Happy and others. Backups `server.py.bak-2026-12-16-b8`, `index.html.bak-2026-12-16-b8`; `claude-lab-check --deep` OK.
- Token use: nothing here calls the model. The summary line and the handoff text are built on the server from the transcript (no `claude -p`). Plan mode makes that one turn cost more (Claude reads and plans first). Dictation is the browser's speech recognition (on iPhone it goes through Apple), needs a secure page, hidden when unsupported.
- Worktree per chat: header button "Worktree: off/on" (and a checkbox on the landing form, stored in localStorage `wtnew`). A new chat then starts as `claude --worktree chat-<MMDD-HHMMSS>`: checkout in `<project>/.claude/worktrees/`, branch `worktree-chat-...`, added to `.git/info/exclude`. The sidebar marks such chats with a branch sign. The Git panel, commit and push use the window's own directory (push does `push -u origin HEAD` there). Resuming a worktree chat starts in its worktree if it still exists; transcripts live in `~/.claude/projects/-home-user-Projects-<project>--claude-worktrees-<name>`. Tested: started in the worktree, no trust prompt. Not built: merge or remove from the page. Claude locks the worktree while its session runs: after closing the window use `git worktree unlock <dir>`, then `git worktree remove <dir>` and `git branch -D <branch>`; merge by hand.
- Tool output: each grey tool line expands on click (input + result, fetched lazily from `GET /api/toolout`). Thinking shows as a collapsible block only if the transcript has text; current transcripts store thinking empty, so normally nothing appears.
- "Always allow" from a prompt: when a Bash prompt is open, `/api/ask` adds a suggested rule (`Bash(git status:*)`) taken from the pending tool call; one button writes it to `<project>/.claude/settings.local.json` (this project only; never the user-wide settings), then answer this prompt with 1. Server refuses compound commands, shells, rm/sudo/curl/ssh/docker/systemctl and similar, and `git push|reset|clean`, `npm run`, installs. Settings files are backed up (`.bak-YYYY-MM-DD`) and written atomically. Tools popup lists the allow rules with a remove button (`GET /api/rules`, `POST /api/rulerm`).
- Plan mode: icon button in the message bar (and "Plan" in the mode badge popup) cycles Shift+Tab to plan mode and back to the mode it came from.
- Voice: microphone button in the message bar. Unverified on the iPhone (needs the certificate trusted, see notes).
- Summary line: dim line under sidebar chats and windows: todo in progress, else last tool call, else first sentence of the last answer (`summary()` in server.py, cached by file mtime).
- Handoff: header button opens an editable text (requests, files edited, open todos, last answer, git state, max 6000 characters) and "Start new chat with this" (`GET /api/handoff`, then `/api/newchat`).
- claude.lab floating input + folder sidebar (2026-12-16): the input bar has no strip behind it any more, just a floating rounded box (720px wide, 24px kept free on each side, max 3 rows, then scrolls). Plan/mic/attach/stop/send are bare icons at half opacity, outlined only on hover. Sidebar: projects are folder rows (arrow + name + chat-count badge when folded; no dot, no state text); the running main session is its own chat row inside the folder with the status dot; not-running projects sort to the bottom, and a project that changes position slides there (FLIP animation, 0.5 s). Backup `index.html.bak-2026-12-16-float`.
- claude.lab finished-task glow (2026-12-16): when a window goes working -> idle while you are not looking at it, its green dot glows twice quickly every 10 s until you open it or it starts working again (client-side, resets on page reload). Backup `index.html.bak-2026-12-16-glow`.
- 2026-12-16: claude.lab sidebar: project arrows (chevrons) enlarged (22 px); "Search chats" row is now a search text box in the sidebar (type 2+ letters, results drop down under it, Esc clears); "All projects" row removed (the "All" button in a project view still goes to the landing page). Backup `index.html.bak-2026-12-16g`.
- 2026-12-16: claude.lab chat on screens >= 900 px: each side (your prompts right, Claude left, tool lines) is capped at 40% of the chat width, so the middle fifth never has text; code blocks, tables and images may cross it. Phones keep the old widths. CSS block `@media (min-width:900px)` after `#cmsgs:after`. Backup `index.html.bak-2026-12-16h`.
- 2026-12-16: claude.lab sidebar: grey summary lines under chats/windows removed; chat and window rows enlarged (13 px to 16 px, more row padding). Backup `index.html.bak-2026-12-16i`.
- 2026-12-16 (fix): the 40% chat cap now targets the `.mw` message wrappers (the first version targeted `.m` and never matched). Measured in headless Chrome on a 1400 px chat: prompts 60-98%, replies 2-40%, tool lines 2-40%, long code blocks cross the middle. Backup `index.html.bak-2026-12-16j`.

### claude.lab: floating input + wine-glass usage icons (2026-12-16)
- `host/nuc/claude-term/index.html` (live copy backup `.bak-2026-12-16-wine`): input box, ask buttons and wait line live in `#cdock`, absolutely positioned over the chat; messages scroll underneath (ResizeObserver pads `#cmsgs`), box is translucent with blur.
- 5h / 7d usage shows a wine-glass SVG per 5% step (0 standing full, 10 tipping, 20 drops, 50 nearly sideways, 65 on its side, 75 puddle, 100 burgundy line) plus the percentage. Generator `WINE` is inline in the page; 10 styles, default style 10 (hand-drawn, user pick; spill amount boosted via `spill:1.9`), `localStorage.wstyle = N` overrides. Sheet: claude.ai artifact 21682d31-ee59-4c87-8221-7a33796accfa.
- Unverified: look of floating box in real browser, icons at 22px in the status strip.
- 2026-12-16: claude.lab sidebar: projects with no running window move to the bottom (above usage), muted; project names normal weight, bold only for projects with a running window and for running chat windows.
- 2026-12-16: claude.lab message box: grows up to ~40% of the screen in whole 22 px lines, scrollbar hidden, no half-cut lines; separate stop button removed - send turns into a stop square while Claude works and the box is empty; prompts sent while Claude works or waits on a permission question are held server-side (server.py queues on 'needs' too) instead of being pasted into the running prompt.
- 2026-12-16: claude.lab message box: Esc stops Claude while it works (closes the / menu first if open); placeholder is now 'Girdi girdi, ko taip smirdi ?'.

## Claude add-ons picks applied (2026-12-16)
Repo mirror: `host/nuc/claude/` (see its README). Wine-glass usage icons untouched.
- Hooks (`~/.claude/hooks`): `guard.py` (PreToolUse) blocks commit/PR trailers, stopping dockerd/Pi-hole, printing secret files, secrets in commands/writes, and makes a daily `.bak-YYYY-MM-DD` of edited config; `nopopup.py` (PostToolUse) flags alert/confirm/prompt in written web files. Deny rules in settings: rm -rf of root/home, mkfs, dd to devices, docker system prune, force push.
- MCP `homelab` (`~/.local/share/homelab-mcp`, `.mcp.json` in repo root): read-only Prometheus + Docker (GET only; the proxy refuses writes). Needs one approval in a fresh session.
- Subagents: logs, research, scout (Haiku), reviewer (Sonnet). Skills: deploy, newservice (includes security review), health, document, open-sheet. Plugin `feature-dev` installed. `frontend-design` evaluated, not installed; review/simplify skipped.
- `~/.claude/CLAUDE.md`: no `cd` prefix, small output, skill pointers.
- Timers (`/usr/local/bin/claude-*`, units in `/etc/systemd/system`): nightly health 07:30 (Haiku only when something is wrong, ntfy), weekly update review Sun 10:00 (Haiku, applies nothing), doc drift Sun 10:30 (no model). Each pushes to ntfy.
- claude.lab: Edit/Write/MultiEdit tool rows open as coloured diffs; "Schedule a chat" on the welcome page (one-shot, max 5 started per day, 20 waiting, store `~/.claude/state/wake.json`).
- ntfy approve-from-phone already existed; real phone tap untested. Playwright MCP installed (project `.mcp.json`, config `host/nuc/claude/playwright/config.json`): headless Chromium shell, `*.lab` mapped to 127.0.0.1 (the NUC does not resolve .lab itself), TLS errors ignored, isolated profile. Needed apt libs (Chromium deps) installed by playwright install-deps. Sites behind Authentik show the sign-in page.
- Unverified: hooks/MCP/agents inside a fresh Claude session, diff look in a real browser, wake form in a browser.
- Shut-off chats (2026-12-16, backup `.bak-2026-12-16-ghost`): clicking the green dot blinks red in place (existing 2.7 s), then the row becomes a grey, non-bold "ghost" row at the bottom of that project's chat list (x removes it, click starts it again). Kept in localStorage `ghosts`; removed automatically once that window runs again. Ghost reopens a fresh window, not the old conversation.
- 2026-12-16: claude.lab chats: every non-archived chat shows in the sidebar (was the 5 newest; Funkcijos had dropped off), chats already open in a window are not listed twice. Trash: deletes are logged to ~/.local/share/claude-projects/trash.jsonl (title, project, original folder); bin icon next to Collapse all opens a panel listing every trashed chat with days left, Restore (moves the transcript back, keeps its name), and restored/expired history. API: GET /api/trash, POST /api/trashrestore.
- 2026-12-16: claude.lab: trash panel also lists archived chats (Unarchive button); projects with more than 8 old chats show the 8 newest plus a '+N more' / 'Show less' toggle.

## Watchdogs (2026-12-16)
- **`/usr/local/bin/nuc-watchdog`** + `nuc-watchdog.timer` (every 1 min, root, python). State: `/var/lib/nuc-watchdog/state.json`. Repo: `host/nuc/watchdog/`. Each fix has a cooldown and a 3-per-hour cap, then it only alerts. `--dry-run` logs without acting.
  - Network: gateway 192.168.1.1 unreachable 5 min -> `networkctl reconfigure`; 10 min -> restart systemd-networkd; 15 min -> reboot (only if uptime > 10 min and no watchdog reboot in the last hour). Router up but internet down 10 min -> alert only.
  - DNS: raw UDP query to Pi-hole 192.168.1.10 (example.com / cloudflare.com); fails 2.5 min while 1.1.1.1 resolves -> `docker restart pihole` (never dockerd). Skipped when the network itself is down.
  - Tailscale: not Running/Online 3 min -> restart tailscaled; NeedsLogin -> alert only.
  - Containers: unhealthy 3 min -> restart; exited with code not 0/137/143 (or OOM) 2 min -> start. Paused containers, `/etc/nuc-watchdog.ignore` and names in `/var/lib/nuc-managed/*.list` are skipped. Plain `docker stop` (code 0/143) is respected.
  - Disk: `/` and `/data` alert at 85%; `/` at 90% auto-cleans (journal to 300M, dangling images, build cache, apt clean; volumes untouched). `/data` not mounted -> urgent alert.
  - Backup: restic snapshot age > 26 h, or newest snapshot < 70% of the previous one's bytes -> alert (repo read every 3 h).
- **`/usr/local/bin/nuc-load-guard`** + `nuc-load-guard.timer` (every 1 min). Levels from the worst of: CPU package temp (80/88/95 C), CPU PSI avg60 (40/70%), MemAvailable (<2/1/0.5 GiB), IO PSI full avg60 (20/40%). L1 throttles background containers to 0.5 CPU (RAM pressure: stops immich_machine_learning, paperless, changedetection); L2 pauses background + arr apps; L3 also pauses immich_server and throttles Jellyfin to 2 CPUs. Up after 2 bad minutes (L3 at once), down after 5 calm minutes; it records what it touched and undoes exactly that, and writes held containers to `/var/lib/nuc-managed/load-guard.list` so nuc-watchdog leaves them alone. Never touched: pihole, nginx, tailscale, authentik, vaultwarden, ntfy, prometheus, databases. Test: `NUC_GUARD_STATE=/tmp/x.json sudo -E nuc-load-guard --simulate temp=90 mem=900` (acts as dry-run).
- Undo: `sudo systemctl disable --now nuc-watchdog.timer nuc-load-guard.timer`; if the guard left anything held: `docker unpause <name>` / `docker update --cpus=0 <name>`.
- Tested: dry-run on live (all quiet), ping/DNS helpers (incl. dead-server negative), crashed container (exit 3) auto-started after 120 s, cooldown, guard simulations L1/L3/step-down/RAM stop (dry). Not tested live: network reboot path, Pi-hole/Tailscale restarts, disk auto-clean, real load shedding.
- claude.lab chat shows grey centered notes for system events (`/clear` -> "Conversation cleared.", compaction -> "Compacted. Saved N tokens (A to B).", local command output). Server `_sys_note()` + `read_chat` emit `k:note` messages, page renders `.sysn`. Backups `*.bak-2026-12-16-notes`. Unverified in a live chat: whether this Claude version writes `postTokens` (if not, the note says "Compacted. Was N tokens.").
- 2026-12-16: claude.lab chat: 3+ consecutive tool calls collapse into one line ('6 steps · Bash ×5, Write · latest call'); click expands the individual calls in place (each still opens its input/result).

### Critical-error and shutdown notifications (2026-12-16)
- **`nuc-shutdown-notify.service`** (`/usr/local/bin/nuc-shutdown-notify`): on stop it sends "Server is rebooting / powering off" to ntfy (reads `systemctl list-jobs` for reboot/poweroff). Ordered After=docker.service so it is stopped before docker and the ntfy container still answers. Booting is covered by `crash-trail-boot` ("Server restarted" / "crashed or lost power"). Real reboot/poweroff not tested (stop-by-hand sends a low-priority "notifier stopped" message).
- **`nuc-critical-watch.service`** (`/usr/local/bin/nuc-critical-watch`, python, Restart=always): follows `journalctl -k` and alerts on OOM kills, disk/NVMe/ATA errors, filesystem errors (remount read-only), machine checks, CPU thermal throttling, kernel panic/oops/lockup/hung task, e1000e hangs. One alert per category per 30 min, later hits counted in the next alert. Tested by writing a fake OOM line to `/dev/kmsg`. Note: `journalctl -k` needs sudo/adm group.
- **nuc-watchdog additions:** every real auto-fix (container restart, Pi-hole restart, tailscaled restart, networkd, network reconfigure) now sends an "Auto-fix - ..." notice; failed systemd services without their own OnFailure alert once per day (`unit:<name>`). Tested with a transient failing unit.
- Undo: `sudo systemctl disable --now nuc-shutdown-notify nuc-critical-watch`.
- 2026-12-16: claude.lab chat colors: diff code blocks green/red per line, shell comments muted, inline code amber, headings and bullets accent, NEEDS YOU / Unverified / Warning / Done labels as colored chips, tool names colored by kind (shell, edit, read, search, web, agent, MCP).
- 2026-12-16: claude.lab chat: while Claude works, a glowing/dimming 'Claude is working on your retarted homelab....' line sits at the end of the output column (before queued prompts); the box above the composer now only shows the waiting-for-answer notice.
- claude.lab drafts: the text box is bound to one draft key (`DK`, set only by `loadDraft`, now called first in `openWin`). A send that fails restores the text only if you are still in that chat, otherwise back into that chat's saved draft. Reproduced the leak in headless Chrome with the old page, fixed in the new. Backup `index.html.bak-2026-12-16-draft`.
- 2026-12-16: claude.lab sidebar: finished-chat dot double-glow repeats every 3 s (was 10 s).
- claude.lab chat window logic: pending prompts (`MQ`) were one global list drawn in whichever chat was open, so your last prompt showed up in other windows until Claude wrote it to the transcript. Now each carries the window key (`wkey()` = project|window|resume) and is drawn only there. Chat, ask and outbox answers that arrive after you switched are dropped, and `openWin` clears the previous chat's queue, box and ask panel at once. Tested in headless Chrome against a stub (old page reproduced the leak). Backup `index.html.bak-2026-12-16-wkey`.
- 2026-12-16: claude.lab top bar: New chat, Worktree, Handoff, Git, Tools, Defaults, Terminal/Chat, Task buttons are icon + small label.
- claude.lab window names: a fresh chat has no transcript id yet, so its rename was dropped and it reverted to "New chat" after refresh. Now `POST /api/chatmeta {project, slot, name}` (no id) keeps it in `winnames.json`; `projects()` returns it as `wname` and moves it onto the chat (names.json) once the window reports its transcript (`win_names_promote`). Backups `*.bak-2026-12-16-winname`.
- claude.lab regression tests: `host/nuc/claude-term/tests/run` (unit.py for server logic on a temp data dir, stub.py + browser.js in headless Chrome for drafts, pending prompts, late answers, failed send, fresh-window rename, grey notes). 21 checks; the pre-change page fails 5 of them. Git pre-commit hook (`tests/pre-commit`, copy to `.git/hooks/`) runs it whenever claude-term files are committed. Add a check for every bug fixed there.
- claude.lab side panels (desktop only): drag the edge of the chat list (left) or the to-do panel (right) to resize (190-520 / 240-560 px, double-click resets), drag past the minimum or use the header buttons / Alt+[ and Alt+] to collapse; sizes and collapsed state in localStorage (sw, swc, rw, rwc). Right panel = personal to-do / check list per chat (not seen by Claude): `GET/POST /api/todos` -> `todos.json`, keyed by transcript id (or `w:<project>|<slot>` until the chat has one, then moved). Tests extended (to-do per chat, resize, collapse, reset); the test run now forces a fine pointer so the desktop layout is exercised. Backups `*.bak-2026-12-16-panels`.
- 2026-12-16: claude.lab usage icon = wine pick 6 (Splash) with a bigger pool (K 1.8, height 1.8x, 104-wide viewBox); WINE2 renderer from docs/design/wine-picks.html replaces the old WINE block

## nuc.lab: NUC Settings and idle manager (2026-12-16)
- **nuc.lab** (Authentik, admins only, app `docker/nuc` -> `~/docker/nuc`, 127.0.0.1:8099, non-root, read-only rootfs, no docker socket). Reached from home.lab Settings -> "Open NUC Settings". Panels: overview, idle manager, load-guard thresholds, watchdog toggles + maintenance mode, tools (test notification, wake all), event log.
- **Config path**: the page writes `/srv/nuc/config.json` (validated and clamped; previous copy `config.json.prev`) and drops command files in `/srv/nuc/cmd/` (`<ms>-<hex6>.json`). Root scripts (`nuc-idle`, `nuc-watchdog`, `nuc-load-guard`) read it through `/usr/local/lib/nuc/nucconf.py`; a missing/corrupt/oversized/symlinked file means built-in defaults (idle = observe). POSTs need `X-NUC: 1`, same-origin Origin and an allowed Host.
- **nuc-idle** (root daemon, `nuc-idle.service`, 127.0.0.1:8100): stops idle apps and starts them on the next visit. Only containers in root-owned `/etc/nuc/idle-apps.json` (repo `host/nuc/nuc-idle/idle-apps.json`) can be touched, plus a hardcoded PROTECTED list. Modes: off (wakes everything), observe (default, only logs), live. Stop mode only (a paused container never gives a 502).
- **nginx**: `conf.d/idle-server.inc` + `idle-location.inc` (non-.conf so they are not auto-included). `mirror` pings the daemon on each authenticated request; `error_page 502 = @idle_wake` shows a self-refreshing "Waking up" page and starts the container. Wired in `logs.conf` (dozzle, 120 min), `failai.conf` (filebrowser, 60 min), `audiobooks.conf` (audiobookshelf, 90 min). Backups `*.bak-2026-12-16-idle`.
- **Coordination**: held apps are listed in `/var/lib/nuc-managed/idle.list` (watchdog skips them); apps held by the load guard are never slept.
- **Kill switch**: set mode Off on the page, or `sudo nuc-idle wake-all`, or stop `nuc-idle` (ExecStopPost wakes all).
- **Before going live**: Uptime Kuma monitors for dozzle/filebrowser/audiobookshelf (docker-type and the "Audiobookshelf" HTTP monitor) would alert when they sleep; set them inactive first (DB backup).
- Watchdog/load guard now honour the page: per-check toggles, `network_reboot`, maintenance mode (no repairs), guard thresholds and enable. Backups `/usr/local/bin/*.bak-2026-12-16-nuc`.
- Tests: `python3 host/nuc/nuc-idle/tests/test_idle.py` (19). Staging: full real-timer cycle on a throwaway container passed (idle 5 min -> stop -> request -> Waking page -> up).
- Known limits: Dozzle's open log stream is one long request, so it can be stopped under an open tab after its idle time; a compromised page process could turn watchdog checks off (root scripts read its config).
- claude.lab header: New chat button removed (sidebar has it), the other buttons are icon-only outlined 36 px with the name as a hover tooltip and 6 px gaps; the right to-do toggle is a slim accent chevron tab. Backup `index.html.bak-2026-12-16-icons`.
- 2026-12-16: claude-pick-bak (/usr/local/bin, src host/nuc/claude-term): snapshot of live claude.lab files before each applied design pick in ~/.local/share/claude-projects/pick-backups/, manifest.tsv logs pick->commit; claude-pick-bak-prune.timer (hourly, User=user) deletes snapshots older than 24 h. Undo one pick: git revert its commit + redeploy; 'claude-pick-bak restore <dir>' drops everything after it too.
- 2026-12-16: claude.lab design pick 'motion': all UI transitions 80 ms linear (status animations unchanged)
- 2026-12-16: claude.lab design pick 'buttons': ghost buttons (no border/fill, orange on hover); primary buttons keep the orange fill
- 2026-12-16: claude.lab design pick 'rows': working state dot is a turning orange ring (off with reduced motion); open chat keeps the orange edge
- claude.lab: slash-command suggestions float above the input (absolute, zero-height anchor) instead of pushing it down; test added. Backup `index.html.bak-2026-12-16-slash`.
- 2026-12-16: claude.lab design pick 'type': Geist variable font (static/geist.woff2, OFL, served at /geist.woff2), 17 px / 1.6 base and messages (landed in c38b5b6)
- 2026-12-16: claude.lab design pick 'empty': empty chat shows only the faint cat (CATSVG from the splash), no words; splash already cat-only
- Added `docs/design/ui-terms.html`: UI vocabulary sheet (annotated claude.lab mockup, searchable glossary, concepts, states, how-to-ask patterns, your choices, 10 ideas). Published as a private artifact.
- 2026-12-16: claude.lab design pick 'sidebar': coloured avatar with a per-project icon (PICO map in index.html; unknown projects get their first letter, colour from a name hash)
- claude.lab: attached pictures show as thumbnails above the prompt bubble (click opens full size); other attachments stay as `[attached: name]`. New `GET /api/upload?project=&f=` serves only images from `<project>/.claude-uploads` (name whitelist, no paths). Backups `*.bak-2026-12-16-thumbs`.
- 2026-12-16: claude.lab design pick 'search': the sidebar search box filters chats and projects in place (sfilt), no drop-down; '+N more' expands while filtering; Esc clears
- 2026-12-16: claude.lab design pick 'status': model/effort/mode moved to the sidebar footer above usage (#sstat), model coloured per family (Opus violet, Sonnet blue, Haiku green, Fable amber); top row keeps only CONTEXT
- 2026-12-16: claude.lab design pick 'settings': gear next to the usage meters; sidebar switches to a settings list (Defaults, Tools, Worktree toggle, Trash, Back)
- 2026-12-16: claude.lab design picks 'chat' (Claude replies in outlined bubbles, yours filled; code blocks may widen the bubble, text stays in the 40% column via 40cqi), 'tools' (icon per tool kind via CSS mask, target in .ttg), 'working' (elapsed timer after the working line, WKS per chat window)
- 2026-12-16: claude.lab design pick 'composer': message box is a rounded pill that grows, paperclip moved inside on the left, send is a filled accent circle on the right (outline when it is Stop)
- claude.lab prompt routing (bug: a prompt typed in a past/archived chat was pasted into the running main window, i.e. into another chat). Now: a prompt in a past chat goes to the window already running that chat, else to a window of its own (slot 1 if the project is off, else the first free slot) started with `--resume <id>`; the view then switches to that window, so the chat moves from the past list to the live rows with its dot and bold name. Server keeps `winres.json` (session -> resumed chat id) so the window stands for that chat before its statusline reports a transcript (and never falls back to the newest chat); entries of closed windows are dropped. Also: the open past row is highlighted, clicking a past row whose chat is running opens that window, a shut-off window row ("ghost") links to its chat and is hidden while that chat is in the list. Tests: past-chat routing (browser) and resume hint (unit). Backups `*.bak-2026-12-16-route`.
- 2026-12-16: claude.lab design pick 'layout': header and context row thinner, no borders, header on page background; floating message box kept
- 2026-12-16: claude.lab design pick 'landing': cat above the notes, larger new-chat box, project chips (with project icons) under it replace the select, worktree toggle below; gear no longer overlaps usage when no chat is open
- 2026-12-16: claude.lab design picks 'confirm' (chat delete and archive act at once; Undo row in place for 5 s via /api/trashrestore or arch:false; Clear, Stop, Push, rule remove keep two-step plus press-and-hold 0.6 s) and 'toast' (apost results flash the clicked button green or red; toast text only on failure or when no button)
- 2026-12-16: claude.lab design pick 'ask': while Claude asks, the pill message box is replaced by the question card with its buttons; a 'Draft kept' line shows the unsent text underneath (body.asking, #caskd)
- claude.lab sidebar: each project lists only 2 past chats, then '+N more' (was 8). Backup *.bak-2026-12-16-more2.
- 2026-12-16: claude.lab design pick 'phone' (<=760px): list page first, chat view slides in, swipe right from the left edge goes back, header scrolls sideways, pill composer stays one row (plan/mic hidden), bubbles 88% wide; 40cqi code-bubble rule limited to >=900px
- 2026-12-16: claude.lab hover captions written under icons (no label box); panel resize rules: chat keeps >=560px, panels shrink then fold on small windows, sidebar footer wraps, reset times hide under 250px, long names ellipsize
