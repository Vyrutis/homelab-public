# Claude add-ons (picks applied 2026-12-16)
Mirror of live files. Live paths: hooks `~/.claude/hooks`, agents `~/.claude/agents`, skills `~/.claude/skills`, MCP `~/.local/share/homelab-mcp` (registered by repo-root `.mcp.json`), scripts `/usr/local/bin/claude-{nightly-health,weekly-updates,doc-drift}` with units in `systemd/`.
`settings-excerpt.json` shows the hook wiring and deny rules inside `~/.claude/settings.json`; `CLAUDE.md.global` mirrors `~/.claude/CLAUDE.md`.
Timers: nightly health 07:30 (Haiku only when problems), weekly updates Sun 10:00 (Haiku, applies nothing), doc drift Sun 10:30 (no model).
