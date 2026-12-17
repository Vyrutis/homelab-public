#!/usr/bin/env python3
"""Claude Code PreToolUse guard (matcher Bash|Edit|Write|MultiEdit). Exit 2 = block, message on stderr.
Rules: no secrets in commands/files, no Claude trailers in commits/PRs, no stopping dockerd/containerd/pihole,
daily .bak copy before editing live config. Reads the ntfy topic itself, never prints it."""
import json, re, sys, os, shutil, time
from pathlib import Path
HOME = Path.home()
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
tool, ti = d.get("tool_name", ""), d.get("tool_input") or {}

def block(msg):
    print("BLOCKED by ~/.claude/hooks/guard.py: " + msg, file=sys.stderr)
    sys.exit(2)

SECRET_RE = [
    r"sk-[A-Za-z0-9_-]{20,}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"github_pat_[A-Za-z0-9_]{30,}", r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"xox[baprs]-[A-Za-z0-9-]{20,}",
    r"(?i)\b(api[_-]?key|apikey|key|secret|token|passw(or)?d)\b\s*[=:]\s*['\"][A-Za-z0-9+/_\-]{20,}['\"]",
    r"(?i)x-api-key:\s*[A-Za-z0-9_\-]{20,}",
]
SECRET_FILES = r"(topic\.txt|samba-password|panel-password|restic-password|\.env\b|ca\.key|\.credentials\.json|id_ed25519|id_rsa)"

def topic():
    try:
        return (HOME / "docker/ntfy/topic.txt").read_text().strip()
    except OSError:
        return ""

def secret_in(text):
    t = topic()
    if t and len(t) >= 6 and t in text:
        return "the ntfy topic"
    for r in SECRET_RE:
        if re.search(r, text):
            return "a key/token/password pattern"
    return ""

if tool == "Bash":
    c = ti.get("command", "")
    if re.search(r"\bgit\b[^\n|;&]*\bcommit\b|\bgh\s+pr\b", c) and re.search(r"(?i)co-authored-by:|generated with|claude\.com/claude-code", c):
        block("no Claude co-author trailer or 'Generated with' line in commits/PRs (CLAUDE.md rule). Remove it and retry.")
    c_nh = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?\n\s*\1\b", "", c, flags=re.S)   # heredoc bodies are text, not commands
    if re.search(r"\b(systemctl|service)\b[^\n;&|]*\b(restart|stop|kill|disable|mask|reload)\b[^\n;&|]*\b(docker|containerd)(\.service|\.socket)?\b", c_nh) \
       or re.search(r"\b(pkill|killall)\b[^\n;&|]*(dockerd|containerd)", c_nh) \
       or re.search(r"\bdocker\s+(restart|stop|kill|rm|pause)\b[^\n;&|]*\bpihole\b", c_nh) \
       or re.search(r"\bdocker\s+compose\b[^\n;&|]*\b(restart|stop|down|kill|rm)\b[^\n;&|]*\bpihole\b", c_nh) \
       or (re.search(r"\bcd\b[^\n;&|]*docker/pihole", c_nh) and re.search(r"\bdocker\s+compose\s+(down|restart|stop)\b", c_nh)):
        block("this stops dockerd/containerd/Pi-hole, which is the house DNS. Ask the user first and say it is approved.")
    if re.search(r"(^|[;&|]\s*|\n\s*)(cat|head|tail|less|more|bat|nl|xxd|strings|tac|od)\s+[^;&|\n]*" + SECRET_FILES, c) and not re.search(r"(>|\|)\s*(/dev/null|wc|md5sum|sha\d*sum)", c):
        block("this would print a secret file to the output. Read it server-side inside $(...) or a script instead; never print it.")
    s = secret_in(c)
    if s:
        block(f"command contains {s}. Keep secrets in files read server-side (e.g. $(cat file)), never inline.")
elif tool in ("Write", "Edit", "MultiEdit"):
    p = ti.get("file_path", "")
    text = ti.get("content") or ti.get("new_string") or "\n".join(e.get("new_string", "") for e in ti.get("edits", []) or [])
    isdoc = p.endswith((".md", ".txt")) and "/memory/" not in p
    s = secret_in(text)
    if s and not p.endswith((".key", ".env")) and "/.claude/hooks/" not in p:
        block(f"the new content of {p} contains {s}. Store secrets in a separate file outside the repo and read them at runtime.")
    live = [HOME / "docker", Path("/etc"), Path("/usr/local/bin"), HOME / ".local/share/claude-projects", HOME / ".claude/settings.json", HOME / ".claude/CLAUDE.md"]
    try:
        fp = Path(p)
        if fp.is_file() and any(fp == l or l in fp.parents for l in live):
            bak = fp.with_name(fp.name + ".bak-" + time.strftime("%Y-%m-%d"))
            if not bak.exists() and ".bak-" not in fp.name:
                shutil.copy2(fp, bak)
    except Exception:
        pass
sys.exit(0)
