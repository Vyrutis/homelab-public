# drop.lab: shared inbox (send files, text and links between devices)

Send something from any device, it appears on all the others within a second, stored on the NUC (`/srv/drop`). Code: `docker/drop`, nginx: `docker/nginx/conf.d/drop.conf`, clients: `host/desktop/drop` (Linux), `host/desktop/drop.ps1` (Windows).

## How it works
- Page `https://drop.lab` (Authentik sign-in): add files (button, drag-drop, paste), send text or links, copy / open / download / pin / delete. The page long-polls, so new items show up without a refresh.
- API with a per-device bearer token (`Authorization: Bearer <token>`) skips SSO: used by the iPhone Shortcut and the scripts. nginx sends browser requests with `X-Via-Sso: 1` (always overwritten there); the app accepts either a valid token or that header, and the header path also needs `X-Drop: 1` for changes.
- Unpinned items are deleted after 30 days (`DROP_KEEP_DAYS`), max file 5 GB (`DROP_MAX_GB`). `/srv/drop` is in the nightly restic backup.
- Limits: reachable only on LAN/Tailscale like everything else. Anything running on the NUC itself can reach 127.0.0.1:8098 and forge the SSO header (same as dash).

## Deploy (NUC)
```bash
sudo install -d -o 1000 -g 1000 /srv/drop
rsync -a docker/drop/ user@192.168.1.10:docker/drop/       # not .env
# on the NUC: make tokens, one per device (>= 16 chars), keep them out of the repo
cd ~/docker/drop
printf 'DROP_TOKENS="iphone:%s,desktop:%s,windows:%s,laptop:%s,dash:%s"\n' $(for i in 1 2 3 4 5; do openssl rand -hex 16; done) > .env   # "dash" = the Drop widget on dash.lab
chmod 600 .env && sudo docker compose up -d
# nginx + certificate + Authentik
cp docker/nginx/conf.d/drop.conf ~/docker/nginx/conf.d/    # back up the old lab.yaml first (.bak-YYYY-MM-DD), then copy the blueprint
echo drop >> ~/ca/names.txt && ~/ca/issue.sh                # reissue cert with the new name
sudo docker exec nginx nginx -t && sudo docker exec nginx nginx -s reload
```
Pi-hole already answers `*.lab`, tailnet-dns too, so no DNS change. Add an Uptime Kuma monitor for `https://drop.lab/health` (expects `ok`) and restart `dash` to show the new tile.

Show a token (so you can paste it into a device): `grep -o 'windows:[0-9a-f]*' ~/docker/drop/.env`.

## iPhone: "Send to NUC" in the Share sheet
Safari/PWAs cannot receive shares on iOS, so use a Shortcut. Needs the local CA trusted on the phone (already the case for other `*.lab` names) and Tailscale on when away from home.

1. Shortcuts app > **+** > name it **Send to NUC**.
2. Settings (i) > turn on **Show in Share Sheet**; Share Sheet Types: Images, Media, Files, PDFs, URLs, Text (or leave all).
3. Actions:
   1. **Repeat with Each** (Shortcut Input)
   2. inside: **Get Contents of URL**
      - URL `https://drop.lab/api/file`, Method **POST**
      - Headers: `Authorization` = `Bearer <iphone token>`, `X-Drop` = `1`, `X-Device` = `iPhone`, `X-Filename` = **URL Encode** of **Repeat Item > Name** (add a Text action "Name" > URL Encode first, so non-ASCII names such as `ąžuolas.pdf` survive; photos are e.g. `IMG_1234.HEIC`)
      - Request Body: **File**, File = **Repeat Item**
   3. End Repeat
4. For plain text or a web link, make a second Shortcut **Send text to NUC** the same way: **Get Contents of URL** `https://drop.lab/api/text`, POST, headers `Authorization`, `Content-Type: application/json`, Request Body **JSON** with key `text` (Text) = **Shortcut Input**.
5. Optional: add the page to the Home Screen (Safari > Share > Add to Home Screen) for the browsing side.

## Linux desktop (CachyOS)
```bash
install -m755 host/desktop/drop ~/.local/bin/drop
mkdir -p ~/.config/homelab && printf '%s\n' '<desktop token>' > ~/.config/homelab/drop-token && chmod 600 ~/.config/homelab/drop-token
drop send photo.jpg ; drop text "hello" ; drop ls ; drop get <id> ~/Downloads ; drop watch   # watch = desktop notification for new items
```
Optional: `drop watch` as a systemd user unit, like `lab-alerts.service`.

## Windows PC / laptop
Browser: `https://drop.lab` is enough. Script (no admin, PowerShell 5.1; the process-only bypass is needed where script execution is disabled):
```powershell
Set-Content -Encoding ascii "$env:USERPROFILE\.drop-token" '<windows token>'
powershell -ExecutionPolicy Bypass -File host\desktop\drop.ps1 send "C:\path\file.zip"
powershell -ExecutionPolicy Bypass -File host\desktop\drop.ps1 install-sendto   # adds Drop to right-click > Send to
```
Windows needs the local CA in the certificate store (`host/nuc/ca/ca.crt`, "Trusted Root Certification Authorities", current user is enough).

## Token handling
Tokens live only in `~/docker/drop/.env` on the NUC and on each device. To revoke a device: remove its entry from `.env` and `sudo docker compose up -d`.

## Tested (2026-12-14, local, not yet deployed)
Server API (auth, upload/download byte-identical, Range, oversize 413, name sanitising, delete, long poll), page at phone width (upload, text, live update from another client), CLI and PowerShell clients. Not tested: nginx config (no nginx here: run `nginx -t` on the NUC), Authentik blueprint, the iPhone Shortcut.
