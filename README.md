# homelab

Configuration and operating notes for a private, self-hosted home server: an Intel NUC8i3BEK2 (Debian 13, hostname `homelab`, Tailscale name `homenuc`) running about 40 containers behind a single reverse proxy with single sign-on. The repo is private. Secrets (`.env` files, the ntfy topic, passwords, the CA key, the restic password) stay on the server and are not committed.

The start page is a custom dashboard (`home.lab`, `docker/dash`): server vitals, links to every service group, and desktop power and CS2 tiles.

![Dashboard home](docs/img/dash-home.png)

| Monitoring | Administration | Settings | Phone |
|---|---|---|---|
| ![Monitoring](docs/img/dash-monitoring.png) | ![Administration](docs/img/dash-admin.png) | ![Settings](docs/img/dash-settings.png) | ![Phone](docs/img/dash-phone.png) |

One scrolling page (Home, Monitor, Storage, Network, CS2, Desktop) plus separate Administration and Settings pages. Administration is an icon tile for the admin page of every app. Dialogs are in-page, in the dashboard's own style.

## Hardware

| Part | Detail |
|---|---|
| Machine | Intel NUC8i3BEK2 (Bean Canyon), BIOS BECFL357.86A.0089 |
| CPU | Intel Core i3-8109U, 2 cores / 4 threads, 3.0 GHz, 28 W |
| Graphics | Intel Iris Plus 655 (used for Jellyfin and Immich hardware transcoding via QSV/OpenVINO) |
| Memory | 24 GB DDR4 SO-DIMM |
| System disk | Samsung MZALQ512HALU 512 GB NVMe (OS, Docker, app data, restic repository) |
| Media disk | Seagate Barracuda ST2000DM008 2 TB 3.5" HDD in a USB enclosure, ext4, mounted at `/data` (no redundancy, not in the restic backup) |
| Network | Intel I219-V gigabit Ethernet (wired to the router); Intel Wireless-AC (CNVi) not used |

## Overview

| Area | Approach |
|---|---|
| Hosting | One NUC, Docker Compose, one stack per service (`~/docker/<service>`, data in `/srv/<service>`) |
| Access | Everything is reached by name (`<service>.lab`) over HTTPS with a private local CA. No ports are forwarded on the router and nothing is exposed to the internet |
| Remote access | Tailscale. A CoreDNS container answers `*.lab` with the server's Tailscale address, so the same names work on phones and laptops away from home |
| Identity | Authentik single sign-on (forward auth in nginx) in front of the admin interfaces |
| DNS / ad blocking | Pi-hole is the house DNS. Wildcard record `*.lab` points to the server |
| Observability | Uptime Kuma (about 45 monitors), Prometheus + Grafana, Dozzle, Scrutiny, ntfy push alerts |
| Backups | Daily restic job on the server, mirrored nightly to a separate disk on the desktop PC; weekly integrity check; restore tested |
| Maintenance | Weekly unattended update of low-risk containers with a health check and an ntfy report; Debian unattended-upgrades; failed systemd units notify via ntfy |

## Services and what they are for

**Media**
- Jellyfin: movie and TV streaming.
- Seerr: request portal for new movies and shows, wired to Sonarr and Radarr.
- Sonarr, Radarr, Prowlarr, qBittorrent: library automation (monitoring, indexing, downloading). Indexers are not configured yet.
- Immich: private photo and video library with phone backup, face and object search (Intel QSV/OpenVINO acceleration configured).
- Audiobookshelf (`knygynas.lab`): audiobook and podcast server with progress sync to the phone app.

**Files and secrets**
- Samba (+ Avahi): network share for the LAN and over Tailscale.
- File Browser Quantum (`failai.lab`): web file manager.
- Vaultwarden: password manager (Bitwarden-compatible), reachable on the tailnet only.
- Backrest: web UI to browse and restore restic snapshots.

**Network and identity**
- Pi-hole: DNS-level ad and tracker blocking, local name resolution.
- tailnet-dns (CoreDNS): serves `*.lab` to Tailscale clients.
- nginx: reverse proxy and TLS termination for all names, with Authentik forward auth.
- Authentik: SSO provider (server, worker, PostgreSQL), applications and providers defined in a blueprint.
- Tailscale: remote access, Tailscale SSH between the NUC and the desktop.

**Monitoring and operations**
- Homepage: start page with live tiles for every service and for the NUC and desktop.
- Uptime Kuma: availability checks and a public-style status page; alerts go to ntfy.
- Prometheus, Grafana, node_exporter, cAdvisor, Glances: metrics, dashboards and alert rules (NUC rebooted, low memory, restart loops).
- Dozzle: live container logs. Scrutiny: disk SMART health. Speedtest Tracker: scheduled internet speed tests.
- ntfy: self-hosted push notifications. Diun: notifies about new image versions. Portainer: container management.

**Desktop integration** (the CachyOS/Hyprland PC)
- `desktop.lab`: wake-on-LAN and remote shutdown panel.
- `term.lab`: web terminal into the desktop (ttyd over Tailscale SSH, persistent tmux session), so tools such as Claude Code can be used from a phone or another computer.
- `notes.lab` (container `notes-sync`): hub that keeps the notepad (`notes.json`: desktop widget, Super+N panel, notes app) identical on every computer. Append-only SQLite operation log behind a token API (also a sticky-note browser page for the phone, container `notes-web`, behind Authentik); each computer syncs at login, after each edit and every 5 minutes, and offline edits merge instead of overwriting.
- `drop.lab` (`docker/drop`, docs in `docs/drop.md`): shared inbox to send files, text and links between the iPhone (Share sheet via Shortcut), desktop, Windows PC and laptop, stored on the NUC.
- `lab` command and `lab-alerts` service: control the homelab from the desktop and show high-priority alerts as desktop notifications.

**Other**
- CS2 dashboard (`cs2.lab`, repo `cs2-dash`): live match page from Game State Integration plus demo statistics in Grafana.
- Minecraft (Paper): configured, not started.

## Layout
- `docker/<service>/compose.yaml`: Docker Compose stacks
- `docker/nginx/conf.d/<name>.conf`: one reverse-proxy config per `*.lab` name
- `docker/authentik/blueprints/`: SSO applications as code
- `homepage/`: Homepage dashboard config; values come from `{{HOMEPAGE_VAR_*}}` set in `.env`
- `host/nuc`: system-level files outside Docker (Samba, Avahi, backups, alerting, auto-update, CA scripts, desktop-control, systemd units). `host/desktop`: scripts that live on the PC. Index and live paths in `host/README.md`
- `docs/homenuc.md`: full setup notes and change history
- `docs/NOTES.md`: handover notes; start here from a new machine

## Placeholders to fill on a rebuild
- `docker/*/.env` (not in repo)
- `docker/diun/compose.yaml`: `CHANGE_ME_TOPIC` = the ntfy topic
