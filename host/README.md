# host/

Files that live outside `~/docker` (system config, scripts, units). Copies of the live files; edit on the machine, then refresh the copy here. No secrets (passwords, keys, tokens) are stored.

## host/nuc (on homelab, 192.168.1.10)
| Repo file | Live path | Note |
|---|---|---|
| `samba/smb.conf` | `/etc/samba/smb.conf` | share `share` -> /srv/share, user user only, LAN + Tailscale; `sudo smbpasswd user` sets the password |
| `avahi/smb.service` | `/etc/avahi/services/smb.service` | iPhone Files "Shhh.." name |
| `avahi/avahi-daemon.conf` | `/etc/avahi/avahi-daemon.conf` | eno1 only, no IPv6 |
| `sysctl/99-homenuc-tailscale.conf` | `/etc/sysctl.d/` | ip_forward + nonlocal bind (Tailscale subnet route, Pi-hole on the Tailscale IP) |
| `backup/homenuc-backup` | `/usr/local/bin/` | restic job (paths, dumps, exclusions) |
| `backup/homenuc-backup.{service,timer}` | `/etc/systemd/system/` | daily ~03:30 |
| `backup/homenuc-backup.env` | `/etc/homenuc-backup.env` | repo path only; the restic password is `/etc/restic-password` (not in repo) |
| `alerts/notify-failure` | `/usr/local/bin/` | posts a failed unit's last log lines to ntfy (topic read from `~/docker/ntfy/topic.txt`) |
| `alerts/notify-failure@.service`, `alerts/homenuc-backup-check.{service,timer}` | `/etc/systemd/system/` | OnFailure target; weekly `restic check` Sun 05:00 |
| `restore-test/homenuc-restore-test` + `.{service,timer}` | `/usr/local/bin/`, `/etc/systemd/system/` | monthly restore test (first Saturday ~11:00): Vaultwarden DB integrity, 3 old files, USB HDD copy; ntfy on pass, notify-failure on fail |
| `watchdog/10-watchdog.conf` | `/etc/systemd/system.conf.d/` | systemd feeds the iTCO hardware watchdog (30 s); a hard hang reboots the NUC |
| `ca/issue.sh`, `ca/names.txt` | `~/ca/` | reissue the nginx cert after adding a name; `ca/ca.crt` is the public CA cert (the CA key is not here) |
| `desktop-control/` | `~/desktop-control/` + `/etc/systemd/system/` | wake/shutdown panel behind `desktop.lab` |
| `filebrowser/config.yaml` | `/srv/filebrowser/quantum/config.yaml` | File Browser Quantum config (admin password comes from `.env`) |
| `cloud-init/` | desktop `~/Projects/nuc` | first-boot seed for the Debian install (`seed-nuc.sh`, password hash filled in at run time) |

### Settings not stored as files
- Pi-hole (`/srv/pihole/etc-pihole/pihole.toml`, holds a password hash, so not copied): upstreams 1.1.1.1 / 1.0.0.1, listeningMode ALL, custom DNS record `100.64.0.1 homenuc.example.ts.net`, wildcard `address=/lab/192.168.1.10` (from `misc.dnsmasq_lines` in pihole.toml; env settings are in `docker/pihole/compose.yaml`).
- Tailscale: `tailscale set --hostname=homenuc --advertise-routes=192.168.1.0/24 --advertise-exit-node`; `tailscale serve` maps `https://homenuc.example.ts.net:8443` -> `http://127.0.0.1:8222` (Vaultwarden). Admin console: route approved, key expiry off, split DNS `lab` -> 100.64.0.1.
- Hostname: `hostnamectl set-hostname homelab`, `/etc/hosts` 127.0.1.1 homelab.
- ufw (default deny in, ufw does not filter Docker-published ports): 22/tcp, 80/tcp, 443/tcp, 8096/tcp, 25565/tcp, 8081/tcp, 53, Samba, 5353/udp from 192.168.1.0/24; 9100, 9090, 8083, 61208, 8090, 8096 from Docker nets 172.16.0.0/12; everything on tailscale0.

## host/desktop (on the CachyOS PC)
- `homenuc-backup-pull` + user `homenuc-backup-pull.{service,timer}` (`~/.local/bin`, `~/.config/systemd/user`): daily ~04:30 rsync of the NUC restic repo to `/mnt/backup/config-bak/homenuc-restic`.
- `lab` (`~/.local/bin`) + `lab.fish` (`~/.config/fish/completions/`): homelab control command.
- `lab-alerts-listen` (`~/.local/bin`) + user `lab-alerts.service`: ntfy alerts as desktop notifications (topic in `~/.config/homelab/ntfy-topic`, not in repo).
- `remote-poweroff` (`~/.local/bin`): called by the NUC over Tailscale SSH to shut the desktop down.
- `term-session` (`~/.local/bin`): entry point of the web terminal (`term.lab`); attaches or creates the persistent tmux session `main` (falls back to a fish login if tmux is missing).
