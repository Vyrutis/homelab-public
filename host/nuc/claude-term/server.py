#!/usr/bin/env python3
"""claude-projects: tiny host-side helper behind claude.lab (127.0.0.1:8199, nginx + Authentik in front).

GET  /, /p/<name>      the Projects page (index.html)
GET  /api/projects     projects in ~/Projects with agent state, recent chats, git info
POST /api/task         {project, text} -> start the agent with that task, or paste it into the running one
Agent state comes from Claude Code hooks (claude-agent-state), never from scraping the screen.
"""
import json, os, re, subprocess, time, pathlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HOME = pathlib.Path.home()
PROJ = HOME / "Projects"
CHATS = HOME / ".claude/projects"
STATE = HOME / ".claude/state/agents"
HERE = pathlib.Path(__file__).resolve().parent
NAME = re.compile(r"^[A-Za-z0-9_-]+$")
DESKTOP_ONLY = [l.strip() for l in (HERE / "desktop-only.txt").read_text().split() if l.strip()] if (HERE / "desktop-only.txt").exists() else []
ENV = {**os.environ, "PATH": f"{HOME}/.local/bin:" + os.environ.get("PATH", ""), "TERM": "xterm-256color"}
_title_cache = {}


def run(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, env=ENV, timeout=k.get("timeout", 8), input=k.get("input"))


def sessions():
    r = run("tmux", "list-sessions", "-F", "#{session_name}")
    return set(r.stdout.split()) if r.returncode == 0 else set()


def chat_title(f):
    key = (str(f), f.stat().st_mtime)
    if key in _title_cache:
        return _title_cache[key]
    title = ""
    try:
        with f.open() as fh:
            for i, line in enumerate(fh):
                if i > 80:
                    break
                try:
                    m = json.loads(line)
                except Exception:
                    continue
                if m.get("type") != "user" or m.get("isMeta"):
                    continue
                c = (m.get("message") or {}).get("content")
                if isinstance(c, list):
                    c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
                c = (c or "").strip()
                if c and not c.startswith(("<", "Caveat")):
                    title = re.sub(r"\s+", " ", c)[:110]
                    break
    except Exception:
        pass
    _title_cache[key] = title
    return title


def recent_chats(name, n=3):
    d = CHATS / ("-home-user-Projects-" + name)
    if not d.is_dir():
        return []
    files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:n]
    return [{"id": f.stem, "ts": int(f.stat().st_mtime), "title": chat_title(f) or "(no text)"} for f in files]


def git_info(p):
    b = run("git", "-C", str(p), "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    dirty = len(run("git", "-C", str(p), "status", "--porcelain").stdout.splitlines())
    return b, dirty


def trusted(name):
    """Read-only: has the user already accepted Claude's folder-trust question for this project?"""
    try:
        c = json.loads((HOME / ".claude.json").read_text()).get("projects", {})
        return bool(c.get(str(PROJ / name), {}).get("hasTrustDialogAccepted"))
    except Exception:
        return False


def agent_state(name, live):
    if not live:
        return {"state": "off", "ts": 0, "prompt": ""}
    try:
        s = json.loads((STATE / f"{name}.json").read_text())
        if s.get("state") in ("working", "needs", "idle"):
            return s
    except Exception:
        pass
    return {"state": "idle", "ts": 0, "prompt": ""}   # session exists, no hook data yet


def projects():
    live = sessions()
    out = []
    for p in sorted(PROJ.iterdir(), key=lambda p: p.name.lower()):
        if not (p / ".git").exists() or not NAME.match(p.name):
            continue
        b, dirty = git_info(p)
        st = agent_state(p.name, f"p-{p.name}" in live)
        out.append({"name": p.name, "branch": b, "dirty": dirty, "running": f"p-{p.name}" in live, "trusted": trusted(p.name),
                    "state": st["state"], "since": st.get("ts", 0), "prompt": st.get("prompt", ""),
                    "chats": recent_chats(p.name)})
    here = {o["name"] for o in out}
    return {"projects": out, "desktop_only": [n for n in DESKTOP_ONLY if n not in here], "now": int(time.time())}


def send_task(name, text):
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project"
    text = text.replace("\r", "").strip()
    if not text or len(text) > 8000:
        return 400, "task is empty or too long"
    s = f"p-{name}"
    if s not in sessions():
        if not trusted(name):
            return 409, "open this project once and answer Claude's folder-trust question; after that tasks can be sent from here"
        r = run("tmux", "new-session", "-d", "-s", s, "-c", str(PROJ / name), "--",
                "bash", "-c", 'claude "$1"; exec bash', "_", text)
        return (200, "started") if r.returncode == 0 else (500, r.stderr[:200])
    st = agent_state(name, True)["state"]
    if st == "needs":
        return 409, "the agent is waiting for an answer in its terminal; open it first"
    run("tmux", "load-buffer", "-b", "claude-task", "-", input=text)
    r = run("tmux", "paste-buffer", "-p", "-d", "-b", "claude-task", "-t", f"={s}:")
    if r.returncode:
        return 500, r.stderr[:200]
    time.sleep(0.4)
    run("tmux", "send-keys", "-t", f"={s}:", "Enter")
    return 200, "sent" if st != "working" else "queued (agent is busy, it will see it next)"


class H(BaseHTTPRequestHandler):
    server_version = "claude-projects"

    def reply(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/projects":
            return self.reply(200, projects())
        if self.path == "/" or re.fullmatch(r"/p/[A-Za-z0-9_-]+", self.path.split("?")[0]):
            return self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/task":
            return self.reply(404, {"error": "not found"})
        origin = self.headers.get("Origin")
        if self.headers.get("X-Requested-With") != "claude-projects" or (origin and not origin.endswith("://claude.lab")):
            return self.reply(403, {"error": "forbidden"})
        try:
            d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 20000)))
            code, msg = send_task(str(d.get("project", "")), str(d.get("text", "")))
        except Exception as e:
            code, msg = 400, str(e)[:100]
        self.reply(code, {"ok": code == 200, "message": msg})

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", 8199), H).serve_forever()
