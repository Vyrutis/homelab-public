---
name: deploy
description: Deploy a homelab change from the repo to its live path on the NUC safely (backup, copy, check, commit as <user>, push). Use when a file under ~/Projects/homelab/{host,docker} was edited and must go live.
disable-model-invocation: true
---
Flow, in order, stop at the first failure:
1. `git -C ~/Projects/homelab status -s` and `git diff --stat`: confirm only the intended files changed.
2. Map repo path to live path (host/nuc/claude-term/* -> ~/.local/share/claude-projects/ and ~/.local/bin; docker/<name>/* -> ~/docker/<name>/; host/nuc/<x> -> /usr/local/bin or /etc as in docs/homenuc.md). If unclear, ask.
3. Back up each live file first: `cp -p <live> <live>.bak-$(date +%F)` (add a letter suffix if it exists). Explain risk before sudo on critical system dirs. Never restart dockerd or Pi-hole.
4. Copy repo file to live, restart only the one affected unit/container (`systemctl restart <unit>` / `docker compose up -d <svc>` in that dir).
5. Verify: claude.lab changes -> `sudo claude-lab-check --deep`; other services -> the service's own URL via curl and `docker ps` health. Report the result honestly.
6. Update docs/homenuc.md (and ~/Documents/setup-docs/ for config changes).
7. Commit as <user>, short imperative message, NO Claude trailer or "Generated with" line, then push.
Output: one diff block (+ verified, - failed), `**Unverified:**` for anything untested.
