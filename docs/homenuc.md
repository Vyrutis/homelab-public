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
- **Cleanuparr** `cleanuparr.lab` (`~/docker/cleanuparr`, 127.0.0.1:11011, networks `arr` + `ntfy_default`). Own login in `.env` (600) but skipped for local/private addresses (setting disableAuthForLocalAddresses; tested: any container on the `arr` network reaches it without login, the host port is 127.0.0.1 only, and the public path goes through Authentik). Trusted networks also list 172.29.0.1/32 and 172.25.0.1/32. Linked: qBittorrent, Sonarr, Radarr. **DRY RUN ON** (only logs what it would do): turn off in Settings > General after a day of sane logs. Queue cleaner every 10 min: failed import 3 strikes (pattern mode Exclude), metadata 6, errored 3, stall rule "Stalled, no progress" 6 strikes public torrents only. Malware blocker left off for now (enable in the UI once dry-run logs look sane). ntfy only on "queue item deleted".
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
