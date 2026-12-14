# homenuc / homelab (Intel NUC8i3BEK2, Debian 13) - services

Reach: `ssh user@192.168.1.10` (key only). Tailscale: homenuc 100.64.0.1, MagicDNS homenuc.example.ts.net.
Compose files: `~/docker/<service>/compose.yaml` on the NUC. Data: `/srv/<service>`. Seed for the install: `~/Projects/nuc`.

## Services and ports
| Service | Port | Notes |
|---|---|---|
| Jellyfin | 8096 (host net) | config cloned from laptop, started only after media copy |
| Pi-hole | 53, 8081 (LAN IP only) | router DNS not switched |
| Homepage | 3000 (also http://home.lab; bare `lab` does not resolve on the desktop, single-label name) | config /srv/homepage/config; static links, no docker socket |
| Uptime Kuma | 3001 | monitors made in the UI |
| Grafana | 3002 | admin password in ~/docker/monitoring/.env; Node Exporter Full dashboard provisioned |
| Prometheus | 9090 (host net) | 90 d retention, scrapes node_exporter 9100, cAdvisor 8082; LAN blocked by ufw, Tailscale open |
| Immich | 2283 | official compose, .env holds DB password (mode 600), photos /srv/immich/library |
| Audiobookshelf | 13378 | /srv/media/audiobooks, /srv/media/podcasts |
| Vaultwarden | 127.0.0.1:8222 | exposed only as https://homenuc.example.ts.net:8443 via `tailscale serve` (tailnet only, no funnel). Sign-ups and invitations off (account created 2026-12-11). Pi-hole local record points the ts.net name to 100.64.0.1 so LAN devices without Tailscale DNS resolve it. |

## Firewall notes
- ufw does NOT filter ports Docker publishes; only the router's NAT protects those. Services published on 0.0.0.0 are reachable from LAN and Tailscale.
- Containers reach host services only through explicit ufw rules: 172.16.0.0/12 -> 9100, 9090, 8096.

## Backups
- `/usr/local/bin/homenuc-backup` (restic), timer `homenuc-backup.timer` daily ~03:30. Repo set in `/etc/homenuc-backup.env`, password in `/etc/restic-password` (copy it somewhere off the NUC).
- Immich DB via `pg_dumpall` to /srv/backups/dumps; Vaultwarden via `/vaultwarden backup`.
- Currently the repo is LOCAL (/srv/backups/restic): protects against mistakes, not disk death. Target to be moved off the NUC.
- Excluded: /srv/media, Prometheus data, Jellyfin cache, live postgres folder.

## Crash forensics
- Persistent journal enabled (/var/log/journal). After an unexpected shutdown: `journalctl -b -1 -e`, plus Prometheus `node_hwmon_temp_celsius` history in Grafana.
- Uptime Kuma on the NUC cannot report the NUC itself going down. Instead Grafana alerts "NUC rebooted" (via ntfy) after it comes back.

## nginx reverse proxy (names)
- Container `nginx` (host network, port 80), config `~/docker/nginx/{nginx.conf,conf.d/*.conf}`, one file per service. Reload: `sudo docker exec nginx nginx -s reload`.
- Names (plain http): home (Homepage; allowed-hosts also has `lab`), jellyfin, immich, audiobooks, kuma, grafana, prometheus, pihole as `<name>.lab`.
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
- Paths (same inside every container and in Jellyfin): Sonarr root `/home/user/Videos/TV`, Radarr root `/home/user/Downloads/movie`, downloads `/srv/media/downloads` (categories tv-sonarr, radarr). Separate bind mounts => imports copy, not hardlink. Renaming is OFF in Sonarr and Radarr so Jellyfin watch history (keyed by file path) stays.
- Wired by API: qBittorrent as download client in Sonarr+Radarr; Sonarr+Radarr as apps in Prowlarr (full sync). NO indexers added, user picks them in Prowlarr. Seerr is on the network but not yet connected (add in Seerr UI -> Settings -> Services: host `sonarr`/`radarr`, port 8989/7878, API key from each app's Settings -> General, profile e.g. HD-1080p, root folder as above).
- qBittorrent: port 6881 not published and no UPnP (incoming peers need a router port forward); torrent traffic leaves on the home IP, no VPN container.
- Existing 106 GB of shows/movies: not imported; use Sonarr/Radarr "Library Import" in the UI when ready.
- Light theme (2026-12-12): theme light, slate, silver borders, coloured charts. Dark versions on the NUC: /srv/homepage/config/bak-2026-12-11/custom.css.v3, settings.yaml.v4.

## Repo (2026-12-12)
- Config mirrored to the private GitHub repo <user>/homelab: `docker/`, `homepage/`, `host/` (system files, see `host/README.md`), this doc. Secrets stay on the NUC. After a change, refresh the copy and push.
- Handover notes and to-do list: `~/NOTES.md` on the NUC, `docs/NOTES.md` in the repo (2026-12-12).

## Authentik and Portainer (added 2026-12-12 night, documented later)
- **Authentik** 2026.11.0 (`~/docker/authentik`, server + worker + postgres 16), `auth.lab` -> 127.0.0.1:9001. Blueprint `~/docker/authentik/blueprints/lab.yaml` defines: Grafana (OIDC, `authentik Admins` -> Grafana Admin), Portainer and Prometheus (forward auth via nginx `auth_request`, outpost path `/outpost.goauthentik.io`). Secrets in `.env` (600); admin password `~/authentik-password.txt` on the NUC. Docker network `sso` joins Grafana and Authentik.
- `.env` has one line without a `NAME=` prefix (looks like a wrapped value). Authentik runs fine; left untouched, on the picks sheet.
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
- **Desktop alerts:** user service `lab-alerts.service` runs `~/.local/bin/lab-alerts-listen`, streams the ntfy topic (Tailscale IP, LAN fallback) and shows each message via notify-send (app name Homelab; priority >= 4 -> critical). Topic copy in `~/.config/homelab/ntfy-topic` (600). Undo: `systemctl --user disable --now lab-alerts`.
- Picks sheet for the next round: https://<link removed>
- **Backup coverage:** `/usr/local/bin/homenuc-backup` now also backs up `/srv/seerr`, `/srv/filebrowser`, `/srv/ntfy`, `/srv/scrutiny/config` (backup `.bak-2026-12-12`; snapshot verified). OnFailure alert tested end to end with a throwaway failing unit.
- **Diun:** ntfy topic moved from compose.yaml into `~/docker/diun/.env` (600), so the compose file is safe in the repo.
- **Desktop alerts while gaming:** only priority >= 4 (backup failure, disk warning) pop up while CS2/gamescope runs.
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
- **Desktop terminal** `term.lab`: nginx `conf.d/term.conf` (Authentik forward auth, app "Desktop terminal", 1 h websocket timeout) -> ttyd on 127.0.0.1:7681 (`/etc/systemd/system/desktop-term.service`, user user) running `ssh -t user@100.64.0.3 ~/.local/bin/term-session` (Tailscale SSH to the desktop). Each browser tab = new fish login on the desktop (not the kitty window itself). Homepage tile Desktop -> Terminal. `term` added to `~/ca/names.txt`, cert reissued.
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
- Next (user, 2026-12-13): Tailscale ACL ssh rule `check` -> `accept` (or keep check + `"checkPeriod": "168h"`); then test term.lab and the desktop Shut down button. API keys for Jellyfin/Immich/ABS still to create in each app's UI.

## 2026-12-14: persistent web terminal, Pi-hole/Audiobookshelf ports
- `desktop-term.service` now runs `~/.local/bin/term-session` on the desktop (tmux session `main`; falls back to a plain fish login while tmux is not installed). Closing the tab or losing the phone connection no longer kills the shell. Backup `desktop-term.service.bak-2026-12-14`. Needs `sudo pacman -S tmux` on the desktop.
- Pi-hole admin and Audiobookshelf are bound to 127.0.0.1 (see the 2026-12-13 entries); README rewritten with an architecture overview and service catalogue.

## 2026-12-14: notes sync hub

- `docker/notes-sync` (stdlib Python + SQLite, 127.0.0.1:8094, data `/srv/notes-sync/{notes.db,tokens}`), nginx `notes.lab` exposes only `/health` and `/v1/sync` (bearer token, no Authentik; other paths 404). Cert reissued with `notes` in `~/ca/names.txt`. `/srv/notes-sync` added to `homenuc-backup`.
- Protocol: clients POST `{client, since, ops}`, receive every op after `since` (their own included). The hub never merges; clients replay the same ordered log, so all converge. A `snapshot` op is accepted only on an empty log.
- New computer: `~/docker/notes-sync/add-client NAME` prints a token once; on that computer `notes-sync.py setup --url https://notes.lab --client NAME` (token on stdin). Client code lives in the hyprland-setup repo (`notes-sync.py`).

- Pending: the laptop is not enrolled yet (sticky reminder set on the desktop).

## 2026-12-14: drop.lab shared inbox (in repo, not deployed yet)
- `docker/drop` (stdlib Python, 127.0.0.1:8098, data `/srv/drop`), nginx `drop.lab` (Authentik for the browser, bearer token for the iPhone Shortcut and scripts), Authentik provider/app `drop` in `lab.yaml`, dash tile, `/srv/drop` in `homenuc-backup`. Clients `host/desktop/drop` and `drop.ps1`. Details, deploy steps and the iPhone Shortcut: `docs/drop.md`.

## Crash trail (2026-12-14)
After an unexplained shutdown: `crash-trail.timer` logs temps/load every 15 s to `/var/log/crash-trail/trail.log`, and `crash-trail-boot.service` sends an ntfy message at boot saying whether the previous boot ended cleanly (urgent if not). See `host/nuc/crash-trail/README.md`.

## Dash Administration page (2026-12-14)
`dash.lab/admin` is a page of its own (not a section of the scrolling Home), reached from the Admin item in the rail and the More menu. It shows an icon tile for the admin or settings page of each app. The list is the `admin` array in `docker/dash/config.json` (group, name, icon, url, note); add or remove entries there and reload, no code change. Backups on the NUC: `*.bak-admin-2026-12-14` in `~/docker/dash/`.

## One homepage (2026-12-14)
`home.lab` is now the custom dash (nginx proxies to 127.0.0.1:8097, same Authentik forward auth); Homepage (port 3000) is stopped (`docker compose stop homepage` in `~/docker/homepage`; start it again with `up -d`). Its `homepage-dockerproxy` must keep running because Uptime Kuma's Docker host uses it. The Kuma monitors named Homepage/homepage were deleted. `dash.lab` 301-redirects to home.lab. Backups: `~/docker/nginx/bak-2026-12-14-onehome/`, `~/docker/dash/config.json.bak-onehome-2026-12-14`. The Homepage rows in the table above are historical.
