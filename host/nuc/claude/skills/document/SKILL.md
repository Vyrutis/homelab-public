---
name: document
description: "Document everything" routine for the homelab: update docs/homenuc.md and setup-docs, rewrite docs/next-up.md (exactly 7 lines), commit and push. Use when the user says document everything.
disable-model-invocation: true
---
1. Append or adjust the relevant section in ~/Projects/homelab/docs/homenuc.md and mirror it to ~/Documents/setup-docs/homenuc.md (config changes also in setup-docs).
2. Rewrite ~/Projects/homelab/docs/next-up.md: exactly 7 lines `N. **Title** - detail`, most important first, built from ~/NOTES.md (To do) + memory open items, minus done, re-ranked across recent sessions. It is shown live on claude.lab.
3. Update memory files with durable facts (not what the repo already records).
4. Commit as <user> (no Claude trailer or "Generated with" line), push.
