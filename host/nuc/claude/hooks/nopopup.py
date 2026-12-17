#!/usr/bin/env python3
"""Claude Code PostToolUse hook (Edit|Write|MultiEdit): homelab web pages must not use browser alert/confirm/prompt.
Checks only the text just written. Exit 2 shows the message to Claude."""
import json, re, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
ti = d.get("tool_input") or {}
p = ti.get("file_path", "")
if not p.endswith((".html", ".htm", ".js", ".mjs")) or not any(x in p for x in ("/Projects/homelab", "/claude-projects/", "/docker/", "/Projects/")):
    sys.exit(0)
text = ti.get("content") or ti.get("new_string") or "\n".join(e.get("new_string", "") for e in ti.get("edits", []) or [])
text = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
m = re.search(r"(?<![\w.$])(window\.)?(alert|confirm|prompt)\s*\(", text)
if m:
    print(f"Homelab rule: no browser {m.group(2)}() popups. Use an inline input or a two-step button instead, then redo this edit.", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
