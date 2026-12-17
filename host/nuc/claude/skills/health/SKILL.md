---
name: health
description: Full homelab health check on the NUC in one short report: containers, alerts, disks, backups, failed units, DNS, Tailscale, claude.lab. Use for "check status", "is everything ok".
---
Prefer the `homelab` MCP tools if present (docker_ps all=true, prom_alerts, prom_down, docker_inspect); else the commands below. Keep output small (--format, head, -n).
- Containers not running or unhealthy; high restart counts.
- `systemctl --failed --no-legend`; `df -h / /data /srv`; backup age from `journalctl -u homenuc-backup -n 5 --no-pager`.
- `claude-lab-check --quiet`; `tailscale status | head -5`; `resolvectl query home.lab | head -3`.
Output exactly one ```diff block (`+` ok, `-` problem) and `**NEEDS YOU:**` only for real decisions. No emoji, no dumps. Never print keys or the ntfy topic.
