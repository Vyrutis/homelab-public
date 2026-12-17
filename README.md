# 🏠 homelab

![Debian 13](https://img.shields.io/badge/Debian-13-A81D33?logo=debian&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-~40_containers-2496ED?logo=docker&logoColor=white)
![Tailscale](https://img.shields.io/badge/Tailscale-private_access-242424?logo=tailscale&logoColor=white)
![SSO](https://img.shields.io/badge/Authentik-single_sign--on-FD4B2D)
![Internet](https://img.shields.io/badge/exposed_to_internet-nothing-2E8B57)

> **A private, self-hosted home server.** An Intel NUC8i3BEK2 (Debian 13, hostname `homelab`, Tailscale name `homenuc`) running about 40 containers behind a single reverse proxy with single sign-on.

```diff
+ Secrets stay on the server: .env files, the ntfy topic, passwords, the CA key, the restic password
+ No ports are forwarded on the router
- The repo is private and is not a backup of the secrets
```

## 🖥️ The dashboard

The start page is a custom dashboard (`home.lab`, `docker/dash`): server vitals, links to every service group, and desktop power and CS2 tiles.

![Dashboard home](docs/img/dash-home.png)

### 📊 Monitoring and storage

| 📈 Monitoring | 💾 Storage and backups |
|---|---|
| ![Monitoring](docs/img/dash-monitoring.png) | ![Storage](docs/img/dash-storage.png) |
| CPU, memory, network, temperature and load over 1 h to 7 d, plus the busiest containers | Nightly restic backup, disk space and SMART drive health |

### 🎮 CS2 and desktop

| 🎯 CS2 | 🖥️ Desktop PC |
|---|---|
| ![CS2](docs/img/dash-cs2.png) | ![Desktop](docs/img/dash-desktop.png) |
| Live match, form, K/D and rounds from game-state data | Wake-on-LAN, shut down and an in-browser terminal |

### 🛠️ Admin, settings and server control

| 🔑 Administration | ⚙️ Settings | 🧰 NUC Settings |
|---|---|---|
| ![Administration](docs/img/dash-admin.png) | ![Settings](docs/img/dash-settings.png) | ![NUC Settings](docs/img/dash-nuc.png) |
| An icon tile for the admin page of every app | Theme, accent, font, widgets; saved on the server | Idle manager, load guard and watchdog switches |

### 📱 Phone

<img src="docs/img/dash-phone.png" alt="Phone" width="260">

One scrolling page (Home, Monitor, Storage, Network, CS2, Desktop) plus separate Administration and Settings pages. Dialogs are in-page, in the dashboard's own style.

## 🧱 Hardware

| Part | Detail |
|---|---|
| Machine | Intel NUC8i3BEK2 (Bean Canyon), BIOS BECFL357.86A.0089 |
| CPU | Intel Core i3-8109U, 2 cores / 4 threads, 3.0 GHz, 28 W |
| Graphics | Intel Iris Plus 655 (used for Jellyfin and Immich hardware transcoding via QSV/OpenVINO) |
| Memory | 24 GB DDR4 SO-DIMM |
| System disk | Samsung MZALQ512HALU 512 GB NVMe (OS, Docker, app data, restic repository) |
| Media disk | Seagate Barracuda ST2000DM008 2 TB 3.5" HDD in a USB enclosure, ext4, mounted at `/data` (no redundancy, not in the restic backup) |
| Network | Intel I219-V gigabit Ethernet (wired to the router); Intel Wireless-AC (CNVi) not used |

## 🗺️ Overview

| Area | Approach |
|---|---|
| Hosting | One NUC, Docker Compose, one stack per service (`~/docker/<service>`, data in `/srv/<service>`) |
| Access | Everything is reached by name (`<service>.lab`) over HTTPS with a private local CA. No ports are forwarded on the router and nothing is exposed to the internet |
| Remote access | Tailscale. A CoreDNS container answers `*.lab` with the server's Tailscale address, so the same names work on phones and laptops away from home |
| Identity | Authentik single sign-on (forward auth in nginx) in front of the admin interfaces |
| DNS / ad blocking | Pi-hole is the house DNS. Wildcard record `*.lab` points to the server |
| Observability | Uptime Kuma (about 45 monitors), Prometheus + Grafana, Dozzle, Scrutiny, ntfy push alerts |
| Backups | Daily restic job on the server, copied to the USB HDD (`/data/backups/restic`) and mirrored nightly to a separate disk on the desktop PC; weekly integrity check; restore tested |
| Maintenance | Weekly unattended update of low-risk containers with a health check and an ntfy report; Debian unattended-upgrades; failed systemd units notify via ntfy |

## 📦 Services and what they are for

Each entry says what the service is in plain words, then what it does here.

**🎬 Media**
- **Jellyfin**: a self-hosted alternative to Netflix. It streams the family's own movies and TV shows to TVs, phones and browsers, and remembers who has watched what.
- **Seerr**: a "request a movie" page. Someone asks for a title there and it is handed to Sonarr or Radarr, which fetch it automatically.
- **Sonarr / Radarr**: robots that look after a TV-show library (Sonarr) and a movie library (Radarr). They watch for new episodes and releases, then rename and file them neatly.
- **Prowlarr**: one place that manages the list of sources Sonarr and Radarr search. Configure a source once and both apps use it (none are configured in this example).
- **Bazarr** (`subs.lab`): finds subtitles (English and Lithuanian) for everything Sonarr and Radarr bring in, and keeps them in sync with the files.
- **Paperless-ngx** (`docs.lab`): scanned letters and invoices, read for text so they can be searched. Own login (no Authentik) so the iPhone app Swift Paperless can use its API token. Postgres dump and files are in the nightly backup.
- **Cleanuparr**: tidies the download queue. It removes downloads that are stuck or contain malware-like files and asks Sonarr/Radarr to search again.
- **qBittorrent**: the download program that Sonarr and Radarr hand their jobs to. Finished files land on the media disk where Jellyfin can see them.
- **Immich**: a private replacement for Google Photos. Phones back up pictures and videos to the NUC, and you can search them by face, place or what is in the photo.
- **Audiobookshelf** (`knygynas.lab`): a server for audiobooks and podcasts. It remembers where you stopped, so the phone app resumes at the same spot.

**🔐 Files and secrets**
- **Samba (+ Avahi)**: the standard Windows-style network folder. It makes one shared folder on the NUC appear in the file manager of any PC or phone on the network.
- **File Browser Quantum** (`failai.lab`): a file manager in the browser. Upload, download and organise the server's files from any device without installing anything.
- **Vaultwarden**: a password manager compatible with the Bitwarden apps. Passwords are stored on the home server instead of a company's cloud, and it is reachable only through Tailscale.
- **Backrest**: a web page for the backups. It shows every saved snapshot and lets you browse and restore files from it.

**🌐 Network and identity**
- **Pi-hole**: a DNS server that blocks ads and trackers for every device in the house. It also gives the services their short local names.
- **tailnet-dns (CoreDNS)**: a tiny name server for Tailscale. It makes the same `*.lab` names work when you are away from home.
- **nginx**: the front door. Every request arrives here, it adds the HTTPS padlock, and it sends the visitor to the right service.
- **Authentik**: single sign-on, one login for many apps. Admin pages sit behind it, so you sign in once instead of once per app.
- **Tailscale**: a private network between your own devices over the internet. It is how phones and laptops reach the server from outside without opening any router ports.

**📈 Monitoring and operations**
- **Uptime Kuma**: checks every few seconds that each service answers, and shows the result on a status page. When something stops responding it sends a phone alert.
- **Prometheus + Grafana (with node_exporter, cAdvisor, Glances)**: Prometheus records numbers over time (CPU, memory, temperature, traffic) and Grafana draws graphs from them. The small helper programs collect the numbers, and alerts fire on things like low memory or a restart loop.
- **Dozzle**: a live view of container log output in the browser. It saves logging into the server to find out why something misbehaves.
- **Scrutiny**: reads the health data built into hard drives and SSDs. It warns before a disk fails.
- **Speedtest Tracker**: runs an internet speed test on a schedule and keeps the history. It shows whether the connection is slower than what the provider promises.
- **ntfy**: a self-hosted push-notification service. Servers send it short messages, which pop up on the phone or the desktop.
- **changedetection.io** (`stebeti.lab`, "Price watch" on the dashboard): watches web pages for a price drop, a product coming back in stock, or any text change, and sends a phone notification.
- **Diun**: watches for new versions of the container images in use. It sends a notice instead of upgrading anything by itself.

**🖥️ Desktop integration** (the CachyOS/Hyprland PC)
- **`desktop.lab`**: a small page with a power button for the main PC. It can switch the computer on over the network (wake-on-LAN) and shut it down remotely. `desktop.lab/summary` gives a short read-only status (desktop on/off, download queue, free disk) for Siri Shortcuts.
- **`term.lab`**: a terminal for the desktop in the browser (ttyd over Tailscale SSH, persistent tmux session). It lets you work on the PC from a phone or another computer, including tools such as Claude Code.
- **`notes.lab`** (container `notes-sync`): keeps one notepad identical on every computer. Each computer syncs at login, after each edit and every 5 minutes, and offline edits are merged instead of overwritten (append-only SQLite operation log behind a token API). A sticky-note page for the phone (`notes-web`) sits behind Authentik.
- **`drop.lab`** (`docker/drop`, docs in `docs/drop.md`): a shared inbox. Send a file, text or link from the iPhone share sheet, and pick it up on the desktop, Windows PC or laptop; it is stored on the NUC.
- **`lab` command and `lab-alerts` service**: a command-line shortcut to control the homelab from the desktop. High-priority alerts appear as normal desktop notifications.
- **`torrent-pick`** (`host/desktop/torrent-pick`): the desktop's handler for magnet links and `.torrent` files. A menu asks whether to download on the desktop or on the NUC, and for the NUC which folder (audiobook, movie, TV, music, podcast, other). The NUC choice goes straight to qBittorrent over SSH.

**🧩 Other**
- **CS2 dashboard** (`cs2.lab`, repo `cs2-dash`): a companion for the game Counter-Strike 2. It shows the live match from the game's built-in data feed and keeps statistics from past demos in Grafana.
- **Minecraft (Paper)**: a Minecraft game server. It is configured but not started.

## 📁 Layout
- `docker/<service>/compose.yaml`: Docker Compose stacks
- `docker/nginx/conf.d/<name>.conf`: one reverse-proxy config per `*.lab` name
- `docker/authentik/blueprints/`: SSO applications as code
- `host/nuc`: system-level files outside Docker (Samba, Avahi, backups, alerting, auto-update, CA scripts, desktop-control, systemd units). `host/desktop`: scripts that live on the PC. Index and live paths in `host/README.md`
- `docs/homenuc.md`: full setup notes and change history
- `docs/NOTES.md`: handover notes; start here from a new machine

## ✏️ Placeholders to fill on a rebuild
- `docker/*/.env` (not in repo)
- `docker/diun/compose.yaml`: `CHANGE_ME_TOPIC` = the ntfy topic
