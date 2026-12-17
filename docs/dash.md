# dash.lab (Homelab) - handover

Copied from the desktop setup-docs homenuc.md on 2026-12-14. Code: docker/dash. Auth map and decisions are in the Homelab note (HANDOVER 2).

## Custom dashboard dash.lab (2026-12-14)
- Served at `home.lab` since 2026-12-14 (Homepage was retired; its stack in `~/docker/homepage` is stopped, not deleted). `dash.lab` only redirects to home.lab. Authentik uses `home-provider` (app "Dashboard") for home.lab; the old dash app and provider were deleted (2026-12-14). Repo `~/Projects/homelab/docker/dash`, deployed to `~/docker/dash` on the NUC (rsync, `sudo docker compose up -d`; static files are mounted live, `server.py` changes need a container restart). Container `dash`, host network, 127.0.0.1:8097; nginx `conf.d/dash.conf` + Authentik provider `dash-provider` / app `dash` (blueprint lab.yaml, backup `.bak-2026-12-14b`); `dash` added to `~/ca/names.txt` (cert reissued).
- Layout: apps icons + CS2 card (top); services by Kuma group (status page `homelab`) and NUC stats (Glances) ; Desktop PC (Wake / Shut down via desktop-control :8091, Terminal -> term.lab); My links.
- Edit apps/icons/terminal/Grafana link: `docker/dash/config.json` (icons in `static/icons`, dashboard-icons PNGs; restart container). My links are edited on the page (Edit button) and saved in `/srv/dash/data/links.json` (seed links in config.json).
- CS2 card: live GSI state from cs2dash :3011/state, last match from `/srv/cs2dash/data/cs2dash.db` (mounted read-only). Tapping it opens a stats overlay (totals, last 10 matches) with a link to the Grafana "CS2 overview".
- POSTs need header `X-Dash: 1`. Data refresh only while the tab is visible.

### Update 2026-12-14 (dash v3)
- Logo (2026-12-14): `static/logo.svg`, a cat sleeping on a server (colours from the dash palette: acc #9db8f5, card #262a33, ok #7bd3a0), shown at 38 px left of the Homelab title in `index.html`. Edit the SVG to recolour; tab icon is still `icons/notes.png`.
- Title is Homelab again. Apps are grouped by category (Media, Files and passwords, Downloads, Monitoring, System).
- Apps section (2026-12-15): logos are 76px with no box or outline, labels 15px, tiles 116px wide (dock 112px). Down apps show only the red dot. Backup `shell.css.bak-2026-12-15` in the live static dir.
- Tab icon (2026-12-15): the sleeping cat everywhere. `index/settings/admin.html` (dash), drop and claude.lab use the cat SVG inline as the tab icon (PNG fallback for Safari). Drop's `icon-180.png` is now the cat too (old one `icon-180.png.bak-2026-12-15` in `~/docker/drop/static`).
- Service history (2026-12-15) on the Monitoring page is a collapsible card: click the header (chevron on the right) to open or close; closed by default, remembers the choice in localStorage `dash.histopen`.
- Service status (2026-12-15): `server.py` `monitor_rows()` takes up/down for container-backed services from Docker itself (read-only proxy), not from Kuma's Docker monitors; Kuma still gives HTTP checks, history bars and uptime %. Reason: restarting `dash-dockerproxy-ro` made Kuma report 14 services down for ~4 min. Falls back to Kuma if Docker gives no answer. Rows carry `source: "docker"` and `kuma_status`. Backup `server.py.bak-2026-12-15` in `~/docker/dash`.
- Drop and Notes app icons (2026-12-15): redrawn as rounded dark tiles in the dash palette (`icons/drop-v2.png`, `icons/notes-v2.png`; new file names because icons are cached for a long time). `config.json` points to them; old `drop.png`/`notes.png` kept; live config backup `config.json.bak-2026-12-15`.
- Logo (2026-12-15): variant #1 "Sleeper" in grey tabby: cat asleep on two racks, `static/logo.svg` (viewBox 2 30 92 98, header height 44 px), PNG icons on a light #e6eaf3 square, same SVG inline as the tab icon. The other 9 variants and the generator stay in `docker/dash/logo-variants`.
- Services card: category chips open a list. One row per item: icon, name, state, on/off switch, gear (settings sheet: status, Docker info, Open/Logs/Restart, display name/category/hide, saved in `/srv/dash/data/settings.json`).
- Docker control goes through two socket proxies on 127.0.0.1: `dash-dockerproxy-ro` (:2377, list/inspect only) and `dash-dockerproxy` (:2376, POST only start/stop/restart; create and exec return 403, tested; stop/restart also allow `kill`).
- Locked (no toggle/restart): nginx, authentik-*, pihole, tailnet-dns, dash, both proxies, homepage-dockerproxy, uptime-kuma. Monitors without a container show a "monitor" tag.
- CS2 card links to `/cs2`: hero with map image, stat tiles, form, K/D trend, CT/T rounds, map cards, match list with per-round strip. Map images in `static/maps`, icons in `static/icons`.
- Repo: `~/Projects/homelab/docker/dash` (uncommitted). Deploy: rsync, then `sudo docker compose up -d` (restart `dash` after server.py/config.json edits).
- Hidden services: "Show hidden" link under the Services chips lists them (dimmed); open the gear and untick Hide, or Reset.
- Reach: :8097 and :2376/:2377 are open to any process on the NUC's own 127.0.0.1; only nginx adds Authentik sign-in.

### Changes 2026-12-14 (summary, newest design)
- One page: Home, Monitor, Storage, Network, CS2 and Desktop are sections of `index.html` (`sec-*.js`, shared `pages.css`); Administration (`admin.html`) and Settings (`settings.html`) are pages of their own. Left rail on desktop, bottom bar plus More menu on the phone. Old `/monitoring` etc. redirect to `/#monitoring`.
- Themes: Bauhaus (default), Light, Warm paper, Dark; accent, font, density and wallpaper are in Settings and saved on the server.
- Switches are fully round in every theme. No browser pop-ups anywhere: `D.confirm()` in `shell.js` is an in-page dialog (Drop and desktop-control have the same dialog). Turning a service off no longer asks; Restart, Shut down and Reset do.
- Administration page: tiles from the `admin` list in `config.json` (group, name, icon, url, note), grouped Media / Downloads / Network and identity / Monitoring / System. Route `/admin` in `server.py`, nav item `Admin` in `shell.js`.
- One homepage: this dash is served at `home.lab`; `dash.lab` redirects. Homepage (the gethomepage app) is stopped. Its `homepage-dockerproxy` container stays running on purpose: Uptime Kuma's Docker host points at it (stopping it made 15 container monitors go red). The two Kuma monitors for Homepage were deleted (DB backup `/srv/kuma/kuma.db.bak-onehome-2026-12-14`).
- Screenshots in `docs/img/dash-*.png` (home, monitoring, storage, cs2, desktop, admin, settings, nuc, phone) are rendered with headless Chrome (docker `zenika/alpine-chrome`, `--virtual-time-budget=20000`) against http://127.0.0.1:8097 (no login on that port). Section shots are crops of one tall full-page render. The NUC Settings shot uses `--host-resolver-rules="MAP nuc.lab 127.0.0.1:8099"`. Avoid the Network section: it shows the Tailscale address and device names.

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

## Panel redesign, phase 1 (2026-12-14, in repo, not deployed)
- Plan: Home + Settings now; Monitoring, Storage & Backups and Network pages next (data from Prometheus, Backrest/restic, Scrutiny, Pi-hole, Tailscale; check each upstream's real port/API on the NUC before building).
- Shared shell: `static/shell.css` + `shell.js` on every page (top bar on desktop, bottom tabs on phones, accent/density from saved settings, helpers in `D.*`, status dot from `/api/summary`). Add a page = add it to `PAGES` in shell.js and a route in server.py like `/settings`.
- Home (`index.html` + `home.js`): greeting, status strip, launcher (press `/`), widgets in the order set in Settings: apps (tabs, favourites), services, NUC, Drop, desktop, CS2, links.
- Settings (`settings.html`): accent, density, refresh, widget order/visibility, apps pin/hide, export/import. Saved in `/srv/dash/data/settings.json` under `ui` (`GET/POST /api/settings/ui`, validated by `clean_ui`).
- Drop widget: `/api/drop`, `/api/drop/text` use `DROP_TOKEN` + `DROP_URL` from `.env`/compose; without a token the widget says Drop is not connected.
- Deploy: rsync `docker/dash`, add `DROP_TOKEN` to `~/docker/dash/.env`, `sudo docker compose up -d` (restart `dash` for server.py changes). Diff against the NUC copy first, v3 was uncommitted there.

## Picks round (2026-12-14)
Left rail + phone bottom tabs; pages Monitoring, Storage (backups, Scrutiny), Network (Pi-hole, Tailscale, speed), CS2 own tab. Themes Bauhaus (default), Light auto, Warm paper, Dark; accent, Geist font (static/fonts, self-hosted), wallpaper upload (/data/wallpaper.jpg, max 900 kB), Focus or Grid home layout with S/M/L sizes, separate phone layout (`split`), command palette (Ctrl K, `g` + h/m/s/n/c/d), quick actions bar, PWA (manifest + icons, served without auth in nginx dash.conf). New widgets: Backups, Speed, Sticky notes (/data/notes.json).
- Settings schema lives twice (`clean()` in static/shell.js, `clean_ui()` in server.py): keep in sync.
- Host: `host/nuc/dash-status/` (root oneshot + 10 min timer) writes /srv/dash/data/status.json (restic + Tailscale). Installed to /usr/local/bin and /etc/systemd/system.
- `.env` needs PIHOLE_KEY (Pi-hole app password).
- Not built: run-backup-now button, update-all-containers button.
- Settings page (2026-12-14): desktop is three columns (Appearance | Home widgets | Home layout + Back up) with the Apps list full width below (3 apps across); below 1250 px two columns, phone one column. Favourite stars in the Apps list are plain 30 px stars (filled yellow when pinned), no circle. Layout only; the settings schema is unchanged.
- Terminal inside the page: Desktop section's Terminal button opens an iframe on `/term/` (nginx `location /term/` in `dash.conf`, Authentik auth, proxies to ttyd 127.0.0.1:7681); "Pop out" opens the old terminal URL. Not tested with a logged-in session.
