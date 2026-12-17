#!/usr/bin/env python3
"""claude-projects: tiny host-side helper behind claude.lab (127.0.0.1:8199, nginx + Authentik in front).

GET  /, /p/<name>      the Projects page (index.html)
POST /api/key {project, slot, key}  whitelisted tmux keys (Escape, BTab, digits)
POST /api/cmd {project, slot, cmd} whitelisted slash commands (/model X, /effort X, /compact)
POST /api/mode {project, slot, mode}  auto|manual|accept (Shift+Tab until the pane shows it)
POST /api/autocompact {model, value}  autoCompactWindow in ~/.claude/settings.json (backup, atomic)
GET  /api/settings?model=  ; POST /api/defaults {project, model, effort, perm}  start defaults used by new windows
POST /api/qdel {project, slot, id} ; POST /api/qedit {project, slot, id, text}  prompts held while the agent is busy (queue.json, delivered when idle)
POST /api/uiorder {group: proj|win:<project>, keys}  sidebar order of projects / extra windows (uiorder.json)
POST /api/chatmeta {project, id, name?, pin?, arch?}  ; POST /api/chatorder {project, ids}  ; POST /api/chatdelete {project, id} (to trash) ; GET /api/trash ; POST /api/trashrestore {project, id}
GET  /api/search?q=  all transcripts ; GET /api/chats?project= all chats incl. archived
GET  /api/ask?project=&w=  numbered menu the window waits on (only in state needs) ; GET /api/slash?project=  custom commands and skills
POST /api/upload?project=&name= (raw body, 15 MB) ; GET /api/git?project=[&diff=1] ; POST /api/gitcommit, /api/gitpush ; GET /api/extras?project= (read-only MCP/skills/hooks)
Background watcher: ntfy push when a window waits in needs for 5 min or a 5+ min task finishes (topic read from ~/docker/ntfy/topic.txt, never logged)
GET  /api/toolout?project=&w=&resume=&id=  full result of one tool call ; GET /api/handoff?project=&w=&resume=  local starter text for a fresh chat
POST /api/allow {project, slot, rule, scope}  write a Bash prefix rule to permissions.allow (project local file or ~/.claude/settings.json) and answer the open prompt with 1 ; GET /api/rules?project= ; POST /api/rulerm
POST /api/newchat also takes worktree:true (claude --worktree chat-<time>); POST /api/mode also takes plan
GET  /api/todos?key= ; POST /api/todos {key, items}  per-chat to-do list (right sidebar, todos.json)
GET  /api/outbox?project=&w=   recent sent/failed messages (outbox.jsonl)
GET  /api/chat?project=&w=&resume=   the conversation of a window as JSON (text + one line per tool call), read from the session transcript
POST /api/task also takes slot (window number) and resume (session id: start that window with claude --resume)
GET  /api/projects     projects in ~/Projects with agent state, recent chats, git info
POST /api/task         {project, text} -> start the agent with that task, or paste it into the running one
GET  /api/wake ; POST /api/wakeadd {project,text,at(epoch)} / /api/wakedel {id}  scheduled one-shot new chats (max 5 started per day)
POST /api/newchat      {project, text} -> start a fresh chat (main window if idle, else the next free p-<project>+N) with that first message
GET  /api/projects also carries "notes": the numbered list in docs/next-up.md (landing page, half opacity)
Agent state comes from Claude Code hooks (claude-agent-state), never from scraping the screen.
Per-window status (model, effort, dir, context %) comes from ~/.claude/statusline.sh, which writes one file per tmux pane into
~/.claude/state/web/; plan usage (5h / 7d) from ~/.claude/state/usage-shared. Both are the same numbers the CLI status line shows.
"""
import secrets, json, os, re, subprocess, time, pathlib, urllib.parse, threading, shutil, difflib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HOME = pathlib.Path.home()
PROJ = HOME / "Projects"
CHATS = HOME / ".claude/projects"
STATE = HOME / ".claude/state/agents"
WEB = pathlib.Path(os.environ.get("CLAUDE_WEB_STATE", HOME / ".claude/state/web"))
USAGE = pathlib.Path(os.environ.get("CLAUDE_USAGE_FILE", HOME / ".claude/state/usage-shared"))
NOTES = pathlib.Path(os.environ.get("CLAUDE_NOTES_FILE", HOME / "Projects/homelab/docs/next-up.md"))
PORT = int(os.environ.get("CLAUDE_PROJECTS_PORT", "8199"))
HERE = pathlib.Path(__file__).resolve().parent
NAME = re.compile(r"^[A-Za-z0-9_-]+$")
DESKTOP_ONLY = [l.strip() for l in (HERE / "desktop-only.txt").read_text().split() if l.strip()] if (HERE / "desktop-only.txt").exists() else []
ENV = {**os.environ, "PATH": f"{HOME}/.local/bin:" + os.environ.get("PATH", ""), "TERM": "xterm-256color"}
_title_cache = {}
DATA = pathlib.Path(os.environ.get("CLAUDE_PROJECTS_DATA", HOME / ".local/share/claude-projects"))
LOCK = threading.RLock()


def jload(name, default):
    try:
        return json.loads((DATA / name).read_text())
    except Exception:
        return default


def jsave(name, obj):   # atomic: temp file then rename, under the lock
    with LOCK:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = DATA / (name + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
        os.replace(tmp, DATA / name)


def outbox_log(rec):
    """Every message is written here BEFORE it is delivered, then the result is appended: a closed window can no longer swallow a prompt."""
    with LOCK:
        DATA.mkdir(parents=True, exist_ok=True)
        with (DATA / "outbox.jsonl").open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def outbox_recent(project, slot, n=15):
    out = {}
    try:
        for line in (DATA / "outbox.jsonl").read_text().splitlines()[-400:]:
            r = json.loads(line)
            if r.get("project") == project and r.get("slot") == slot:
                out[r["id"]] = {**out.get(r["id"], {}), **r}
    except Exception:
        pass
    return sorted(out.values(), key=lambda r: r["ts"])[-n:]


def run(*a, **k):
    if a and a[0] == "tmux" and os.environ.get("CLAUDE_TMUX_SOCKET"):   # test instances use their own tmux server
        a = ("tmux", "-L", os.environ["CLAUDE_TMUX_SOCKET"]) + a[1:]
    return subprocess.run(a, capture_output=True, text=True, env=ENV, timeout=k.get("timeout", 8), input=k.get("input"))


def sessions():
    r = run("tmux", "list-sessions", "-F", "#{session_name}")
    return set(r.stdout.split()) if r.returncode == 0 else set()


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def window_status():
    """tmux session name (p-<project>[+N]) -> {model, effort, dir, ctx, h5, h5r, d7, d7r} from the statusline's pane files."""
    out = {}
    r = run("tmux", "list-panes", "-a", "-F", "#{pane_id} #{session_name}")
    if r.returncode != 0 or not WEB.is_dir():
        return out
    live = {}
    for line in r.stdout.splitlines():
        pid, _, sess = line.partition(" ")
        if sess.startswith("p-"):
            live[pid] = sess
    best = {}
    for pid, sess in live.items():
        f = WEB / pid
        try:
            f_ = f.read_text().rstrip("\n").split("\x1f")
            mt = f.stat().st_mtime
        except Exception:
            continue
        if len(f_) not in (8, 9) or (sess in best and best[sess][0] > mt):
            continue
        best[sess] = (mt, {"model": f_[0], "effort": f_[1], "dir": f_[2], "ctx": _num(f_[3]),
                           "h5": _num(f_[4]), "h5r": _num(f_[5]), "d7": _num(f_[6]), "d7r": _num(f_[7]),
                           "tp": f_[8] if len(f_) == 9 else ""})
    for sess, (_, v) in best.items():
        out[sess] = v
    try:   # drop files of panes that no longer exist (tmux restarted / window closed)
        gone = {p.name for p in WEB.iterdir() if re.fullmatch(r"%[0-9]+", p.name)} - set(live)
        allp = {l.split(" ")[0] for l in run("tmux", "list-panes", "-a", "-F", "#{pane_id}").stdout.splitlines()}
        for g in gone - allp:
            (WEB / g).unlink(missing_ok=True)
    except Exception:
        pass
    _winres_apply(out, set(live.values()))
    return out


def _winres_apply(out, live_sessions):
    """A window started with --resume <id> has no transcript path until its statusline first draws: until then it stands for that chat (so the sidebar and the chat view
    never fall back to another chat). Hints of windows that are gone are dropped."""
    try:
        h = jload("winres.json", {})
        if not h:
            return
        gone = [k for k in h if k not in live_sessions]
        for k, v in h.items():
            if k in live_sessions and not (out.get(k) or {}).get("tp"):
                m = re.fullmatch(r"p-([\w-]+?)(?:\+\d+)?", k)
                f = chat_file(m.group(1), v) if m else None
                if f:
                    out[k] = {**{"model": "", "effort": "", "dir": "", "ctx": None, "h5": None, "h5r": None, "d7": None, "d7r": None}, **(out.get(k) or {}), "tp": str(f)}
        if gone:
            with LOCK:
                h = jload("winres.json", {})
                for k in gone:
                    h.pop(k, None)
                jsave("winres.json", h)
    except Exception:
        pass


def winres_set(session, cid):
    with LOCK:
        h = jload("winres.json", {})
        h[session] = cid
        jsave("winres.json", h)


def usage():
    """Plan usage as the status line last saw it; a window that already reset is not shown."""
    try:
        p5, r5, p7, r7 = USAGE.read_text().split()[:4]
    except Exception:
        return {"h5": None, "h5r": None, "d7": None, "d7r": None}
    now = time.time()
    h5, h5r, d7, d7r = _num(p5), _num(r5), _num(p7), _num(r7)
    if h5r is None or h5r < now:
        h5 = h5r = None
    if d7r is None or d7r < now:
        d7 = d7r = None
    return {"h5": h5, "h5r": h5r, "d7": d7, "d7r": d7r}


def notes():
    """Numbered lines of next-up.md -> [{title, detail}], at most 7. Claude rewrites that file when asked to document everything."""
    out = []
    try:
        for line in NOTES.read_text().splitlines():
            m = re.match(r"^\s*\d+\.\s+(.*\S)\s*$", line)
            if not m:
                continue
            t = m.group(1)
            b = re.match(r"^\*\*(.+?)\*\*\s*[-\u2013\u2014:]?\s*(.*)$", t)
            out.append({"title": b.group(1) if b else t, "detail": (b.group(2) or "") if b else ""})
    except Exception:
        pass
    return out[:7]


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


UUID = re.compile(r"^[0-9a-f-]{36}$")


def chat_meta():
    return jload("names.json", {})


def chat_dir(name):
    return CHATS / ("-home-user-Projects-" + name)


WTSEP = "--claude-worktrees-"


def chat_dirs(name):
    """The project's transcript folder plus those of its worktree chats (Claude names a worktree's folder <project>--claude-worktrees-<name>)."""
    d = chat_dir(name)
    return ([d] if d.is_dir() else []) + sorted(CHATS.glob("-home-user-Projects-" + name + WTSEP + "*"))


def chat_file(name, cid):
    for d in chat_dirs(name):
        if (d / (cid + ".jsonl")).is_file():
            return d / (cid + ".jsonl")
    return None


def recent_chats(name, n=5, arch=False):
    """Pinned chats first (in saved order), then the newest others. Archived ones are hidden unless arch=True. Names come from names.json."""
    ds = chat_dirs(name)
    if not ds:
        return []
    meta = chat_meta()
    files = sorted([f for d in ds for f in d.glob("*.jsonl")], key=lambda p: p.stat().st_mtime, reverse=True)
    pins, rest, na = [], [], 0
    for f in files:
        m = meta.get(f.stem, {})
        if m.get("arch"):
            na += 1
            if not arch:
                continue
        item = {"id": f.stem, "ts": int(f.stat().st_mtime), "title": m.get("name") or chat_title(f) or "(no text)",
                "named": bool(m.get("name")), "pin": bool(m.get("pin")), "arch": bool(m.get("arch")), "order": m.get("order", 0),
                "wt": WTSEP in f.parent.name, "sum": summary(f) if not arch else ""}
        (pins if item["pin"] else rest).append(item)
    pins.sort(key=lambda c: (c["order"], -c["ts"]))
    out = pins + (rest if arch else rest[:n])
    if out:
        out[0]["narch"] = na
    return out


def win_name_set(name, slot, nm):
    """Name for a window that has no transcript yet (fresh chat): kept in winnames.json, moved onto the chat once its id is known."""
    try:
        slot = int(slot)
    except Exception:
        return 400, "bad slot"
    if not NAME.match(name) or slot < 1:
        return 404, "unknown chat"
    nm = re.sub(r"\s+", " ", str(nm)).strip()[:80]
    with LOCK:
        wn = jload("winnames.json", {})
        if nm:
            wn[f"{name}|{slot}"] = nm
        else:
            wn.pop(f"{name}|{slot}", None)
        jsave("winnames.json", wn)
    return 200, "saved"


def win_names_promote(name, slot, tp):
    """Pending name of a window -> the chat's own name once the window reports its transcript. Returns the pending name while there is none yet."""
    key = f"{name}|{slot}"
    wn = jload("winnames.json", {})
    nm = wn.get(key)
    if not nm:
        return ""
    cid = pathlib.Path(tp).stem if tp else ""
    if not UUID.match(cid):
        return nm
    with LOCK:
        meta = jload("names.json", {})
        meta.setdefault(cid, {}).setdefault("name", nm)
        jsave("names.json", meta)
        wn = jload("winnames.json", {})
        wn.pop(key, None)
        jsave("winnames.json", wn)
    return ""


TODO_KEY = re.compile(r"^[\w.|:+-]{1,90}$")


def todos_get(key):
    """Personal to-do / check list of one chat (key = transcript id, or w:<project>|<slot> before the chat has one)."""
    if not TODO_KEY.match(key):
        return 400, {"error": "bad key"}
    return 200, {"items": jload("todos.json", {}).get(key, [])}


def todos_set(key, items):
    if not TODO_KEY.match(key) or not isinstance(items, list):
        return 400, "bad request"
    clean = []
    for it in items[:200]:
        if not isinstance(it, dict):
            continue
        t = re.sub(r"\s+", " ", str(it.get("t", ""))).strip()[:300]
        if t:
            clean.append({"id": re.sub(r"[^\w-]", "", str(it.get("id", "")))[:24] or str(int(time.time() * 1000)), "t": t,
                          "d": bool(it.get("d")), "ts": int(it.get("ts") or time.time())})
    with LOCK:
        all_ = jload("todos.json", {})
        if clean:
            all_[key] = clean
        else:
            all_.pop(key, None)
        jsave("todos.json", all_)
    return 200, "saved"


def chat_set(name, cid, d):
    if not cid and "slot" in d and "name" in d:
        return win_name_set(name, d.get("slot"), d.get("name"))
    if not NAME.match(name) or not UUID.match(cid) or not chat_file(name, cid):
        return 404, "unknown chat"
    with LOCK:
        meta = jload("names.json", {})
        m = meta.setdefault(cid, {})
        if "name" in d:
            nm = re.sub(r"\s+", " ", str(d["name"])).strip()[:80]
            if nm:
                m["name"] = nm
            else:
                m.pop("name", None)
        for k in ("pin", "arch"):
            if k in d:
                if d[k]:
                    m[k] = True
                else:
                    m.pop(k, None)
        if d.get("pin") and "order" not in m:
            m["order"] = 1000 + int(time.time()) % 100000
        if not m:
            meta.pop(cid)
        jsave("names.json", meta)
    return 200, "saved"


def chat_order(name, ids):
    if not NAME.match(name) or not isinstance(ids, list):
        return 400, "bad request"
    with LOCK:
        meta = jload("names.json", {})
        for i, cid in enumerate(ids):
            if isinstance(cid, str) and UUID.match(cid) and cid in meta:
                meta[cid]["order"] = i
        jsave("names.json", meta)
    return 200, "saved"


def ui_order(group, keys):
    if not re.fullmatch(r"proj|win:[A-Za-z0-9_-]+", str(group)) or not isinstance(keys, list) or len(keys) > 200 \
            or not all(isinstance(k, str) and 0 < len(k) < 60 for k in keys):
        return 400, "bad request"
    with LOCK:
        o = jload("uiorder.json", {})
        o[group] = keys
        jsave("uiorder.json", o)
    return 200, "saved"


def chat_delete(name, cid):
    """Moves the transcript to the trash folder (kept 30 days), never removes it outright."""
    f = chat_file(name, cid) if NAME.match(name) and UUID.match(cid) else None
    if not f:
        return 404, "unknown chat"
    for w in window_status().values():
        if w.get("tp", "").endswith(cid + ".jsonl"):
            return 409, "this chat is open in a window; close the window first"
    t = DATA / "trash" / name
    t.mkdir(parents=True, exist_ok=True)
    title = chat_meta().get(cid, {}).get("name") or chat_title(f) or "(no text)"
    trash_log({"ts": int(time.time()), "project": name, "id": cid, "title": title, "dir": str(f.parent), "ev": "trashed"})
    shutil.move(str(f), str(t / (cid + ".jsonl")))
    (t / (cid + ".jsonl")).touch()   # the trash age counts from now
    with LOCK:
        meta = jload("names.json", {})
        if meta.pop(cid, None) is not None:
            jsave("names.json", meta)
    for old in (DATA / "trash").glob("*/*.jsonl"):
        if time.time() - old.stat().st_mtime > 30 * 86400:
            old.unlink()
    return 200, "moved to trash (kept 30 days)"


def trash_log(rec):
    with LOCK, open(DATA / "trash.jsonl", "a") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def trash_list():
    """Every chat ever trashed, newest first: restorable ones still have their file in trash/, the rest expired or were restored."""
    last = {}
    try:
        for ln in (DATA / "trash.jsonl").read_text().splitlines():
            try:
                r = json.loads(ln)
                last[(r["project"], r["id"])] = {**last.get((r["project"], r["id"]), {}), **r}
            except Exception:
                pass
    except FileNotFoundError:
        pass
    for f in (DATA / "trash").glob("*/*.jsonl"):   # trashed before the log existed
        k = (f.parent.name, f.stem)
        if k not in last:
            last[k] = {"ts": int(f.stat().st_mtime), "project": k[0], "id": k[1], "title": chat_title(f) or "(no text)", "ev": "trashed"}
    out = []
    for (pn, cid), r in last.items():
        f = DATA / "trash" / pn / (cid + ".jsonl")
        live = r.get("ev") == "trashed" and f.is_file()
        out.append({"project": pn, "id": cid, "title": r.get("title", ""), "ts": r.get("tts", r["ts"]) if r.get("ev") != "trashed" else r["ts"],
                    "state": "trash" if live else ("restored" if r.get("ev") == "restored" else "expired"),
                    "left": max(0, 30 - int((time.time() - f.stat().st_mtime) // 86400)) if live else 0})
    return sorted(out, key=lambda x: -x["ts"])[:500]


def trash_restore(name, cid):
    if not NAME.match(name) or not UUID.match(cid):
        return 400, "bad request"
    f = DATA / "trash" / name / (cid + ".jsonl")
    if not f.is_file():
        return 404, "not in the trash any more"
    rec = next((x for x in trash_list() if x["project"] == name and x["id"] == cid), {})
    dirs = chat_dirs(name)
    dest = None
    try:
        for ln in (DATA / "trash.jsonl").read_text().splitlines():
            r = json.loads(ln)
            if r.get("id") == cid and r.get("dir"):
                dest = pathlib.Path(r["dir"])
    except Exception:
        pass
    if not dest or CHATS not in dest.parents:
        dest = dirs[0] if dirs else chat_dir(name)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.move(str(f), str(dest / (cid + ".jsonl")))
    t = rec.get("title", "")
    if t and t != "(no text)":
        with LOCK:
            meta = jload("names.json", {})
            meta.setdefault(cid, {})
            if isinstance(meta[cid], dict) and not meta[cid].get("name"):
                meta[cid]["name"] = t[:80]
                jsave("names.json", meta)
    trash_log({"ts": int(time.time()), "project": name, "id": cid, "ev": "restored", "tts": rec.get("ts", 0)})
    return 200, "restored"


def search_chats(q, limit=30):
    q = q.strip().lower()
    if len(q) < 2:
        return []
    meta = chat_meta()
    res = []
    for d in CHATS.glob("-home-user-Projects-*"):
        name = d.name[len("-home-user-Projects-"):].split(WTSEP)[0]
        for f in d.glob("*.jsonl"):
            try:
                st = f.stat()
                if st.st_size > 30_000_000:
                    continue
                nm = (meta.get(f.stem, {}).get("name") or "")
                title = nm or chat_title(f) or "(no text)"
                hit = q in title.lower()
                snip = ""
                if not hit:
                    with f.open() as fh:
                        for line in fh:
                            if q not in line.lower():
                                continue
                            try:
                                m = json.loads(line)
                            except Exception:
                                continue
                            if m.get("type") not in ("user", "assistant") or m.get("isMeta"):
                                continue
                            c = (m.get("message") or {}).get("content")
                            if isinstance(c, list):
                                c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                            c = re.sub(r"\s+", " ", c or "")
                            i = c.lower().find(q)
                            if i >= 0:
                                snip = ("\u2026" if i > 40 else "") + c[max(0, i - 40):i + 80]
                                hit = True
                                break
                if hit:
                    res.append({"project": name, "id": f.stem, "ts": int(st.st_mtime), "title": title, "snip": snip,
                                "arch": bool(meta.get(f.stem, {}).get("arch"))})
            except Exception:
                continue
    res.sort(key=lambda r: -r["ts"])
    return res[:limit]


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


def agent_state(name, live):   # name may be "<project>" or "<project>+N"
    if not live:
        return {"state": "off", "ts": 0, "prompt": ""}
    try:
        s = json.loads((STATE / f"{name}.json").read_text())
        if s.get("state") in ("working", "needs", "idle"):
            return s
    except Exception:
        pass
    return {"state": "idle", "ts": 0, "prompt": ""}   # session exists, no hook data yet


def win_sum(st):
    tp = (st or {}).get("tp", "")
    f = pathlib.Path(tp) if tp else None
    return summary(f) if f and f.suffix == ".jsonl" and CHATS in f.resolve().parents and f.is_file() else ""


def projects():
    live = sessions()
    ws = window_status()
    out = []
    for p in sorted(PROJ.iterdir(), key=lambda p: p.name.lower()):
        if not (p / ".git").exists() or not NAME.match(p.name):
            continue
        b, dirty = git_info(p)
        st = agent_state(p.name, f"p-{p.name}" in live)
        extra = []
        for s_ in sorted(live):
            m = re.fullmatch(r"p-" + re.escape(p.name) + r"\+(\d+)", s_)
            if m:
                e = agent_state(f"{p.name}+{m.group(1)}", True)
                extra.append({"slot": int(m.group(1)), "state": e["state"], "since": e.get("ts", 0), "prompt": e.get("prompt", ""),
                              "status": ws.get(s_), "mode": pane_mode(s_), "sum": win_sum(ws.get(s_)),
                              "wname": win_names_promote(p.name, int(m.group(1)), (ws.get(s_) or {}).get("tp", ""))})
        extra.sort(key=lambda x: x["slot"])
        out.append({"name": p.name, "branch": b, "dirty": dirty, "running": f"p-{p.name}" in live, "trusted": trusted(p.name),
                    "state": st["state"], "since": st.get("ts", 0), "prompt": st.get("prompt", ""),
                    "wname": win_names_promote(p.name, 1, (ws.get(f"p-{p.name}") or {}).get("tp", "")), "status": ws.get(f"p-{p.name}"), "sum": win_sum(ws.get(f"p-{p.name}")), "mode": pane_mode(f"p-{p.name}") if f"p-{p.name}" in live else "", "defaults": jload("defaults.json", {}).get(p.name, {}), "chats": recent_chats(p.name, 1000), "extra": extra})
    here = {o["name"] for o in out}
    return {"names": {k: v["name"] for k, v in chat_meta().items() if v.get("name")}, "usage": usage(), "notes": notes(), "uiorder": jload("uiorder.json", {}), "projects": out, "desktop_only": [n for n in DESKTOP_ONLY if n not in here], "now": int(time.time())}


def _slot_name(name, slot):
    return f"p-{name}" + (f"+{slot}" if slot > 1 else "")


def transcript_file(name, slot, resume):
    """JSONL of the conversation shown in a window: an explicit resume id, else the path the window's statusline reported, else the newest chat of the project."""
    d = CHATS / ("-home-user-Projects-" + name)
    if resume:
        return chat_file(name, resume)
    tp = (window_status().get(_slot_name(name, slot)) or {}).get("tp", "")
    if tp:
        f = pathlib.Path(tp)
        if f.suffix == ".jsonl" and CHATS in f.resolve().parents:
            return f   # may not exist yet (fresh chat, no message written): then the window shows empty, never another chat
    if slot == 1 and d.is_dir():
        fs = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        return fs[0] if fs else None
    return None


def _tool_line(b):
    i = b.get("input") or {}
    v = i.get("command") or i.get("file_path") or i.get("pattern") or i.get("path") or i.get("url") or i.get("description") or i.get("prompt") or ""
    return (b.get("name", "tool") + (": " + re.sub(r"\s+", " ", str(v))[:140] if v else ""))


def _sys_note(m):
    """Grey one-liner for system records: compaction result, local command output."""
    st = m.get("subtype")
    if st == "compact_boundary":
        cm = m.get("compactMetadata") or {}
        pre, post = cm.get("preTokens"), cm.get("postTokens")
        if isinstance(pre, int) and isinstance(post, int) and pre >= post:
            return "Compacted. Saved %s tokens (%s to %s)." % (f"{pre - post:,}", f"{pre:,}", f"{post:,}")
        return "Compacted." + (" Was %s tokens." % f"{pre:,}" if isinstance(pre, int) else "")
    if st == "local_command":
        tx = re.sub(r"</?local-command-std(out|err)>", "", str(m.get("content", ""))).strip()
        return tx[:600] or None
    return None


def read_chat(name, slot, resume):
    if not NAME.match(name) or not (PROJ / name / ".git").exists() or (resume and not re.fullmatch(r"[0-9a-f-]{36}", resume)):
        return 404, {"error": "unknown project"}
    f = transcript_file(name, slot, resume)
    if not f:
        return 200, {"messages": [], "mtime": 0, "file": "", "queued": q_list(name, slot)}
    if not f.is_file():
        return 200, {"messages": [], "mtime": 0, "file": f.stem, "queued": q_list(name, slot)}
    msgs = []
    try:
        with f.open() as fh:
            for line in fh:
                try:
                    m = json.loads(line)
                except Exception:
                    continue
                t = m.get("type")
                if t == "system":
                    n_ = _sys_note(m)
                    if n_:
                        msgs.append({"r": "system", "k": "note", "t": n_})
                    continue
                if t not in ("user", "assistant") or m.get("isMeta") or m.get("isSidechain"):
                    continue
                c = (m.get("message") or {}).get("content")
                if isinstance(c, str):
                    c = [{"type": "text", "text": c}]
                    mm = re.match(r"\s*<command-name>/?([\w:-]+)</command-name>", c[0]["text"])
                    if mm and mm.group(1) == "clear":
                        msgs.append({"r": "system", "k": "note", "t": "Conversation cleared."})
                        continue
                for b in c or []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "text":
                        tx = b.get("text", "").strip()
                        if not tx or (t == "user" and tx.startswith(("<", "Caveat", "[Request interrupted"))):
                            continue
                        if msgs and msgs[-1]["r"] == t and t == "assistant" and msgs[-1]["k"] == "text":
                            msgs[-1]["t"] += "\n\n" + tx
                        else:
                            msgs.append({"r": t, "k": "text", "t": tx[:20000]})
                    elif b.get("type") == "tool_use" and t == "assistant":
                        msgs.append({"r": t, "k": "tool", "t": _tool_line(b), "id": str(b.get("id", ""))[:60]})
                    elif b.get("type") == "thinking" and t == "assistant" and str(b.get("thinking", "")).strip():
                        msgs.append({"r": t, "k": "think", "t": str(b["thinking"]).strip()[:4000]})
    except Exception as e:
        return 500, {"error": str(e)[:100]}
    return 200, {"messages": msgs[-400:], "mtime": int(f.stat().st_mtime), "file": f.stem, "queued": q_list(name, slot)}


def _tail_lines(f, nbytes=400000):
    """Last lines of a transcript (the first, possibly cut, line is dropped when the file was cut)."""
    try:
        sz = f.stat().st_size
        with f.open("rb") as fh:
            if sz > nbytes:
                fh.seek(sz - nbytes)
                fh.readline()
            return [l.decode("utf-8", "replace") for l in fh.read().splitlines()]
    except Exception:
        return []


def _blocks(m):
    c = (m.get("message") or {}).get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return [b for b in (c or []) if isinstance(b, dict)]


_sum_cache = {}


def summary(f):
    """One local line on what a chat is doing: the todo in progress, else the last tool call (if it ended on one), else the first sentence of the last answer. No model call; cached by file mtime."""
    try:
        key = (str(f), f.stat().st_mtime)
    except Exception:
        return ""
    if key in _sum_cache:
        return _sum_cache[key]
    todo, last_text, last_tool, last_kind = "", "", "", ""
    for line in _tail_lines(f):
        try:
            m = json.loads(line)
        except Exception:
            continue
        if m.get("type") not in ("user", "assistant") or m.get("isMeta") or m.get("isSidechain"):
            continue
        for b in _blocks(m):
            if m["type"] == "assistant" and b.get("type") == "tool_use":
                last_tool, last_kind = _tool_line(b), "tool"
                if b.get("name") == "TodoWrite":
                    todo = ""
                    for t_ in (b.get("input") or {}).get("todos") or []:
                        if isinstance(t_, dict) and t_.get("status") == "in_progress":
                            todo = str(t_.get("activeForm") or t_.get("content") or "")
            elif m["type"] == "assistant" and b.get("type") == "text" and b.get("text", "").strip():
                last_text, last_kind = b["text"].strip(), "text"
            elif m["type"] == "user" and b.get("type") == "text" and not b.get("text", "").startswith(("<", "Caveat", "[Request")):
                last_kind = "user"
    out = ""
    if todo:
        out = todo
    elif last_kind == "tool":
        out = last_tool
    elif last_text:
        ls = [re.sub(r"^[+\-!]\s+", "", re.sub(r"[`*#>_]", "", l).strip()) for l in last_text.splitlines() if l.strip() and not l.strip().startswith("```")]
        ls = [l for l in ls if l and l != "diff"]
        out = re.split(r"(?<=[.!?:])\s", ls[0], maxsplit=1)[0] if ls else ""
    out = re.sub(r"\s+", " ", out).strip()[:110]
    if len(_sum_cache) > 400:
        _sum_cache.clear()
    _sum_cache[key] = out
    return out


def edit_diff(tool, i):
    """Unified-diff text for Edit/MultiEdit/Write tool input (None for other tools). Capped; display only."""
    try:
        pairs = []
        if tool == "Edit":
            pairs = [(i.get("old_string", ""), i.get("new_string", ""))]
        elif tool == "MultiEdit":
            pairs = [(e.get("old_string", ""), e.get("new_string", "")) for e in (i.get("edits") or [])]
        elif tool == "Write":
            pairs = [("", i.get("content", ""))]
        else:
            return None
        out = []
        for old, new in pairs:
            out += list(difflib.unified_diff(str(old).splitlines(), str(new).splitlines(), lineterm="", n=2))[2:] if old else ["+" + l for l in str(new).splitlines()]
            out.append("")
        txt = "\n".join(out).strip("\n")
        return (txt[:8000] + "\n... (cut)") if len(txt) > 8000 else txt
    except Exception:
        return None


def tool_output(name, slot, resume, tid):
    """Full result text of one tool call (lazy: the chat poll only carries the call line)."""
    if not NAME.match(name) or not (PROJ / name / ".git").exists() or not re.fullmatch(r"[A-Za-z0-9_-]{4,60}", tid or "") \
            or (resume and not re.fullmatch(r"[0-9a-f-]{36}", resume)):
        return 404, {"error": "unknown"}
    f = transcript_file(name, slot, resume)
    if not f or not f.is_file():
        return 404, {"error": "no transcript"}
    inp = ""
    dif = None
    try:
        with f.open() as fh:
            for line in fh:
                if tid not in line:
                    continue
                try:
                    m = json.loads(line)
                except Exception:
                    continue
                for b in _blocks(m):
                    if b.get("type") == "tool_use" and b.get("id") == tid:
                        i = b.get("input") or {}
                        inp = json.dumps(i, indent=1, ensure_ascii=False)[:3000]
                        dif = edit_diff(b.get("name"), i)
                        if dif is not None:
                            inp = str(i.get("file_path", ""))
                    if b.get("type") == "tool_result" and b.get("tool_use_id") == tid:
                        c = b.get("content")
                        if isinstance(c, list):
                            c = "\n".join(str(x.get("text", "")) if isinstance(x, dict) else str(x) for x in c)
                        return 200, {"input": inp, "diff": dif, "output": str(c or "")[:20000], "error": bool(b.get("is_error"))}
    except Exception as e:
        return 500, {"error": str(e)[:100]}
    return 200, {"input": inp, "diff": dif, "output": "(no result yet)", "error": False}


def handoff(name, slot, resume):
    """Starter text for a fresh chat, built locally from the transcript, git and todos. No model call; the user edits it before sending."""
    if not NAME.match(name) or not (PROJ / name / ".git").exists() or (resume and not re.fullmatch(r"[0-9a-f-]{36}", resume)):
        return 404, {"error": "unknown project"}
    f = transcript_file(name, slot, resume)
    if not f or not f.is_file():
        return 404, {"error": "no transcript to hand off"}
    reqs, files, todos, last, cwd = [], [], [], "", ""
    try:
        with f.open() as fh:
            for line in fh:
                try:
                    m = json.loads(line)
                except Exception:
                    continue
                cwd = m.get("cwd") or cwd
                if m.get("type") not in ("user", "assistant") or m.get("isMeta") or m.get("isSidechain"):
                    continue
                for b in _blocks(m):
                    if m["type"] == "user" and b.get("type") == "text":
                        tx = b.get("text", "").strip()
                        if tx and not tx.startswith(("<", "Caveat", "[Request")):
                            reqs.append(re.sub(r"\s+", " ", tx)[:300])
                    elif m["type"] == "assistant" and b.get("type") == "text" and b.get("text", "").strip():
                        last = b["text"].strip()
                    elif m["type"] == "assistant" and b.get("type") == "tool_use":
                        i = b.get("input") or {}
                        if b.get("name") in ("Edit", "Write", "MultiEdit", "NotebookEdit") and i.get("file_path"):
                            fp = str(i["file_path"]).replace(str(HOME), "~")
                            if fp not in files:
                                files.append(fp)
                        if b.get("name") == "TodoWrite":
                            todos = [t_ for t_ in (i.get("todos") or []) if isinstance(t_, dict)]
    except Exception as e:
        return 500, {"error": str(e)[:100]}
    g = lambda *a: run("git", "-C", cwd if cwd and pathlib.Path(cwd).is_dir() else str(PROJ / name), *a, timeout=15).stdout
    br, st = g("rev-parse", "--abbrev-ref", "HEAD").strip(), g("status", "--porcelain").splitlines()
    out = [f"This continues an earlier chat in {name} (it got long, so I started fresh). Read this, then wait for my next instruction; do not redo finished work.", ""]
    out.append(f"Branch: {br or '?'}" + (f", {len(st)} uncommitted file(s): " + ", ".join(l[3:] for l in st[:10]) if st else ", working tree clean"))
    if cwd and cwd != str(PROJ / name):
        out.append(f"Working directory of that chat: {cwd.replace(str(HOME), '~')}")
    out += ["", "What I asked for, oldest to newest:"] + ["- " + r for r in reqs[-6:]]
    if files:
        out += ["", "Files it edited: " + ", ".join(files[-20:])]
    op = [t_ for t_ in todos if t_.get("status") != "completed"]
    if op:
        out += ["", "Still open:"] + ["- " + str(t_.get("content", ""))[:150] + (" (in progress)" if t_.get("status") == "in_progress" else "") for t_ in op[:10]]
    if last:
        out += ["", "Its last message, trimmed:", last[:1200] + ("..." if len(last) > 1200 else "")]
    return 200, {"text": "\n".join(out)[:6000]}


# permission rules written from the page: Bash prefix rules only
RULE_BAD_FIRST = {"rm", "sudo", "dd", "mkfs", "chmod", "chown", "eval", "bash", "sh", "zsh", "fish", "python", "python3", "node", "perl", "ruby",
                  "ssh", "scp", "rsync", "curl", "wget", "nc", "kill", "pkill", "killall", "systemctl", "docker", "env", "xargs", "tee", "su",
                  "mv", "cp", "find", "awk", "sed", "source", "exec", "nohup", "crontab", "mount", "umount", "reboot", "shutdown", "tmux", "git-crypt"}
RULE_BAD_PAIR = {("git", "push"), ("git", "reset"), ("git", "clean"), ("npm", "run"), ("npm", "exec"), ("npm", "publish"), ("pnpm", "run"), ("pnpm", "exec"),
                 ("yarn", "run"), ("make", "install"), ("pip", "install"), ("pip3", "install"), ("apt", "install"), ("apt", "remove"), ("go", "run"), ("cargo", "run")}
RULE_RE = re.compile(r"^Bash\(([A-Za-z0-9_./-]+(?: [A-Za-z0-9_./=-]+){0,3}):\*\)$")
RULE_FILES = {"project": lambda n: PROJ / n / ".claude/settings.local.json"}   # project only, never ~/.claude/settings.json


def rule_ok(rule):
    m = RULE_RE.match(rule or "")
    if not m:
        return False
    w = m.group(1).split()
    if w[0] in MULTI and len(w) < 2:
        return False
    return w[0] not in RULE_BAD_FIRST and (w[0], w[1] if len(w) > 1 else "") not in RULE_BAD_PAIR


def _rules_rw(path, fn):
    """Read-modify-write permissions.allow in a settings file: backup of an existing file, atomic replace, under the lock."""
    with LOCK:
        try:
            d = json.loads(path.read_text()) if path.exists() else {}
        except Exception:
            return 500, "settings file is not valid JSON; not touching it"
        allow = d.setdefault("permissions", {}).setdefault("allow", [])
        if not isinstance(allow, list):
            return 500, "permissions.allow is not a list"
        r = fn(allow)
        if r is not None:
            return r
        if path.exists():
            shutil.copy2(path, str(path) + ".bak-" + time.strftime("%Y-%m-%d"))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=2) + "\n")
        os.replace(tmp, path)
    return 200, "saved"


def allow_rule(name, slot, rule, scope):
    if not NAME.match(name) or not (PROJ / name / ".git").exists() or scope not in RULE_FILES:
        return 404, "unknown project or scope"
    if not rule_ok(rule):
        return 400, "that rule is not allowed from here (Bash prefix rules only, no shells, deletion, network or service commands)"
    path = RULE_FILES[scope](name)

    def add(allow):
        if rule not in allow:
            allow.append(rule)
        return None
    code, msg = _rules_rw(path, add)
    if code == 200 and scope == "project":   # keep the local settings file out of git without touching .gitignore
        try:
            ex = PROJ / name / ".git/info/exclude"
            if ex.is_file() and ".claude/settings.local.json" not in ex.read_text():
                ex.write_text(ex.read_text().rstrip("\n") + "\n.claude/settings.local.json\n")
        except Exception:
            pass
    return code, msg


def remove_rule(name, rule, scope):
    if not NAME.match(name) or not (PROJ / name / ".git").exists() or scope not in RULE_FILES:
        return 404, "unknown project or scope"

    def rm(allow):
        if rule not in allow:
            return 404, "no such rule"
        allow.remove(rule)
        return None
    return _rules_rw(RULE_FILES[scope](name), rm)


def list_rules(name):
    out = []
    for sc in ("project",):
        try:
            for r in (json.loads(RULE_FILES[sc](name).read_text()).get("permissions") or {}).get("allow") or []:
                out.append({"rule": str(r)[:200], "scope": sc})
        except Exception:
            pass
    return out


def pending_bash(name, slot):
    """The Bash command a waiting window asks about: the last tool call of its transcript if it has no result yet."""
    f = transcript_file(name, slot, None)
    if not f or not f.is_file():
        return ""
    cmd, tid, done = "", "", set()
    for line in _tail_lines(f, 120000):
        try:
            m = json.loads(line)
        except Exception:
            continue
        for b in _blocks(m):
            if b.get("type") == "tool_use":
                tid, cmd = b.get("id"), ((b.get("input") or {}).get("command", "") if b.get("name") == "Bash" else "")
            elif b.get("type") == "tool_result":
                done.add(b.get("tool_use_id"))
    return "" if tid in done else str(cmd)[:500]


MULTI = {"git", "npm", "pnpm", "yarn", "docker", "apt", "pip", "pip3", "cargo", "go", "make", "gh", "systemctl", "journalctl", "tmux", "kubectl"}


def suggest_rule(cmd):
    """Suggested prefix for a single simple command; nothing for compound commands, redirects or substitutions."""
    if not cmd or re.search(r"[;&|<>`$\\\n(){}]", cmd):
        return ""
    w = cmd.split()
    if not w or not re.fullmatch(r"[A-Za-z0-9_./-]+", w[0]):
        return ""
    n = 2 if w[0] in MULTI and len(w) > 1 and re.fullmatch(r"[a-z][a-z0-9-]*", w[1]) else 1
    rule = "Bash(" + " ".join(w[:n]) + ":*)"
    return rule if rule_ok(rule) else ""


def send_task(name, text, slot=1, resume=None, worktree=False):
    oid = "%x" % int(time.time() * 1000)
    outbox_log({"id": oid, "ts": int(time.time()), "project": name, "slot": slot if isinstance(slot, int) else 1, "text": str(text)[:8000], "status": "pending"})
    if isinstance(slot, int) and 1 <= slot <= 99 and NAME.match(name) and not resume and _slot_name(name, slot) in sessions() \
            and agent_state(name if slot == 1 else f"{name}+{slot}", True)["state"] in ("working", "needs") and str(text).strip() and len(str(text)) <= 8000:
        q_add(name, slot, oid, str(text).replace("\r", "").strip())   # held here until the agent is idle: shown, editable and deletable in the chat
        outbox_log({"id": oid, "ts": int(time.time()), "project": name, "slot": slot, "status": "sent", "error": ""})
        return 200, "queued"
    code, msg = _send_task(name, text, slot, resume, worktree)
    outbox_log({"id": oid, "ts": int(time.time()), "project": name, "slot": slot if isinstance(slot, int) else 1, "status": "sent" if code == 200 else "failed", "error": "" if code == 200 else msg})
    return code, msg


def _qkey(name, slot):
    return f"{name}|{slot}"


def q_list(name, slot):
    return jload("queue.json", {}).get(_qkey(name, slot), [])


def q_add(name, slot, qid, text):
    with LOCK:
        q = jload("queue.json", {})
        q.setdefault(_qkey(name, slot), []).append({"id": qid, "text": text, "ts": int(time.time())})
        jsave("queue.json", q)


def q_change(name, slot, qid, text=None):
    """text None = delete, else replace. Returns (code, msg)."""
    if not NAME.match(name) or not isinstance(slot, int) or not 1 <= slot <= 99 or not isinstance(qid, str):
        return 400, "bad request"
    if text is not None:
        text = str(text).replace("\r", "").strip()
        if not text or len(text) > 8000:
            return 400, "empty or too long"
    with LOCK:
        q = jload("queue.json", {})
        lst = q.get(_qkey(name, slot), [])
        hit = [x for x in lst if x["id"] == qid]
        if not hit:
            return 404, "already sent"
        if text is None:
            lst.remove(hit[0])
        else:
            hit[0]["text"] = text
        q[_qkey(name, slot)] = lst
        jsave("queue.json", {k: v for k, v in q.items() if v})
    return 200, "deleted" if text is None else "saved"


def q_drain():
    """Deliver the oldest held prompt of each window once its agent is idle (4 s pause after each delivery so the state can flip to working)."""
    last = {}
    while True:
        try:
            for key, lst in list(jload("queue.json", {}).items()):
                name, _, sl = key.partition("|")
                slot = int(sl)
                if not lst or time.time() - last.get(key, 0) < 4 or _slot_name(name, slot) not in sessions():
                    continue
                if agent_state(name if slot == 1 else f"{name}+{slot}", True)["state"] != "idle":
                    continue
                with LOCK:
                    q = jload("queue.json", {})
                    cur_ = q.get(key, [])
                    if not cur_:
                        continue
                    item = cur_.pop(0)
                    jsave("queue.json", {k: v for k, v in q.items() if v})
                last[key] = time.time()
                code, msg = _send_task(name, item["text"], slot, None, False)
                if code != 200:
                    outbox_log({"id": item["id"], "ts": int(time.time()), "project": name, "slot": slot, "text": item["text"], "status": "failed", "error": msg})
        except Exception:
            pass
        time.sleep(1)


def _send_task(name, text, slot=1, resume=None, worktree=False):
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project"
    text = text.replace("\r", "").strip()
    if not text or len(text) > 8000:
        return 400, "task is empty or too long"
    if not isinstance(slot, int) or not 1 <= slot <= 99 or (resume and not re.fullmatch(r"[0-9a-f-]{36}", resume)):
        return 400, "bad window"
    s = _slot_name(name, slot)
    if s not in sessions():
        if not trusted(name):
            return 409, "open this project once and answer Claude's folder-trust question; after that tasks can be sent from here"
        wt = None
        if worktree and not resume:
            wt = "chat-" + time.strftime("%m%d-%H%M%S")
            exclude_worktrees(name)
        r = run("tmux", "new-session", "-d", "-s", s, "-c", start_dir(name, resume), "--", *start_cmd(name, text, resume, wt))
        if r.returncode == 0 and resume:
            winres_set(s, resume)
        return (200, "started") if r.returncode == 0 else (500, r.stderr[:200])
    st = agent_state(name if slot == 1 else f"{name}+{slot}", True)["state"]
    if st == "needs":
        return 409, "the agent is waiting for an answer in its terminal; open it first"
    run("tmux", "load-buffer", "-b", "claude-task", "-", input=text)
    r = run("tmux", "paste-buffer", "-p", "-d", "-b", "claude-task", "-t", f"={s}:")
    if r.returncode:
        return 500, r.stderr[:200]
    time.sleep(0.4)
    run("tmux", "send-keys", "-t", f"={s}:", "Enter")
    return 200, "sent" if st != "working" else "queued (agent is busy, it will see it next)"


MODES = {"auto": "auto mode on", "manual": "manual mode on", "accept": "accept edits on", "plan": "plan mode on"}
SETTINGS = HOME / ".claude/settings.json"
DEF_OK = {"model": {"", "opus", "sonnet", "haiku", "fable"}, "effort": {"", "low", "medium", "high", "xhigh"},
          "perm": {"", "auto", "manual", "acceptEdits", "plan"}}


def pane_mode(s):
    r = run("tmux", "capture-pane", "-p", "-t", f"={s}:")
    for line in reversed([l for l in r.stdout.splitlines() if l.strip()][-6:]):
        for k, v in MODES.items():
            if v in line:
                return k
    return ""


def set_mode(name, slot, mode):
    s = window_name(name, slot)
    if not s:
        return 404, "no running window"
    if mode not in ("auto", "manual", "accept", "plan"):
        return 400, "mode not allowed"
    for _ in range(5):
        cur = pane_mode(s)
        if cur == mode:
            return 200, "mode is " + mode
        if not cur:
            return 409, "cannot read the current mode (a prompt is open?)"
        run("tmux", "send-keys", "-t", f"={s}:", "BTab")
        time.sleep(0.5)
    return 500, "could not reach that mode"


def model_id(display):
    return "claude-" + re.sub(r"[^a-z0-9]+", "-", display.lower()).strip("-")


def ctx_setting(display):
    mid = model_id(display)
    try:
        d = json.loads(SETTINGS.read_text())
        return {"id": mid, "window": (d.get("modelSettings", {}).get(mid) or {}).get("autoCompactWindow")}
    except Exception:
        return {"id": mid, "window": None}


def set_autocompact(display, val):
    mid = model_id(display)
    if not isinstance(val, int) or not 50000 <= val <= 1000000:
        return 400, "value must be 50000 to 1000000"
    with LOCK:
        d = json.loads(SETTINGS.read_text())
        ms = d.setdefault("modelSettings", {})
        if mid not in ms:
            return 404, "unknown model"
        bak = SETTINGS.with_name(SETTINGS.name + ".bak-2026-12-16-ui")
        if not bak.exists():
            bak.write_text(SETTINGS.read_text())
        ms[mid]["autoCompactWindow"] = val
        tmp = SETTINGS.with_name(SETTINGS.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=2))
        os.replace(tmp, SETTINGS)
    return 200, "saved"


def start_cmd(name, text, resume=None, wt=None):
    """bash -c argv for starting claude in a new tmux window, with the project's saved defaults (model, effort, permission mode)."""
    d = jload("defaults.json", {}).get(name, {})
    fl = []
    if d.get("model") in DEF_OK["model"] and d.get("model"):
        fl += ["--model", d["model"]]
    if d.get("effort") in DEF_OK["effort"] and d.get("effort"):
        fl += ["--effort", d["effort"]]
    if d.get("perm") in DEF_OK["perm"] and d.get("perm"):
        fl += ["--permission-mode", d["perm"]]
    if resume:
        fl += ["--resume", resume]
    if wt:
        fl += ["--worktree", wt]
    return ("bash", "-c", 'claude "$@"; exec bash', "_", *fl, text)


def start_dir(name, resume=None):
    """Directory to start in: a resumed worktree chat goes back into its worktree (if it still exists), everything else into the project."""
    f = chat_file(name, resume) if resume else None
    if f and WTSEP in f.parent.name:
        try:
            for line in f.open():
                c = json.loads(line).get("cwd")
                if c:
                    return c if pathlib.Path(c).is_dir() else str(PROJ / name)
        except Exception:
            pass
    return str(PROJ / name)


def exclude_worktrees(name):
    try:
        ex = PROJ / name / ".git/info/exclude"
        if ex.is_file() and ".claude/worktrees/" not in ex.read_text():
            ex.write_text(ex.read_text().rstrip("\n") + "\n.claude/worktrees/\n")
    except Exception:
        pass


def set_defaults(name, d):
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project"
    clean = {k: d.get(k, "") for k in DEF_OK}
    if any(clean[k] not in DEF_OK[k] for k in DEF_OK):
        return 400, "bad value"
    allp = jload("defaults.json", {})
    allp[name] = clean
    jsave("defaults.json", allp)
    return 200, "saved"


KEYS = {"Escape": "Escape", "BTab": "BTab", "Up": "Up", "Down": "Down", "Enter": "Enter", "1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6"}
CMD_OK = re.compile(r"^/(model (opus|sonnet|haiku|fable|claude-[a-z0-9-]+)|effort (low|medium|high|xhigh|max)|compact( [\w .,'-]{0,200})?|clear)$")


def window_name(name, slot):
    if not NAME.match(name) or not (PROJ / name / ".git").exists() or not isinstance(slot, int) or not 1 <= slot <= 99:
        return None
    s = _slot_name(name, slot)
    return s if s in sessions() else None


OPT = re.compile(r"^\s*(?:[\u276f>\u203a]\s*)?(\d)[.)]\s+(\S.*?)\s*$")


def ask_info(name, slot):
    """If the window is waiting on a numbered menu (permission prompt, choice list), return its question, detail lines and options."""
    s = window_name(name, slot)
    if not s:
        return None
    st = agent_state(name if int(slot) <= 1 else f"{name}+{slot}", True)
    if st.get("state") != "needs":
        return None
    lines = run("tmux", "capture-pane", "-p", "-t", f"={s}:", "-S", "-45").stdout.splitlines()
    lines = [l.rstrip() for l in lines]
    while lines and not lines[-1].strip():
        lines.pop()
    # the menu is the last run of option lines (footer hints like "Esc to cancel" may follow)
    end = None
    for i in range(len(lines) - 1, -1, -1):
        if OPT.match(lines[i]):
            end = i
            break
        if len(lines) - i > 8:
            return None
    if end is None:
        return None
    opts, i = [], end
    while i >= 0 and (OPT.match(lines[i]) or (opts and lines[i].startswith("   ") and not OPT.match(lines[i]) and lines[i].strip())):
        m = OPT.match(lines[i])
        if m:
            opts.append({"n": int(m.group(1)), "t": m.group(2)})
        i -= 1
    opts.reverse()
    if len(opts) < 2 or opts[0]["n"] != 1 or any(o["n"] > 6 for o in opts):
        return None
    ctx = [re.sub(r"^[\s\u2502\u2503|]+|[\s\u2502\u2503|]+$", "", l) for l in lines[max(0, i - 14):i + 1]]
    ctx = [l for l in ctx if l and not re.fullmatch(r"[\u2500-\u257f\s\-=]+", l)]
    q = ctx[-1] if ctx else ""
    sug = ""
    if any("Bash command" in l for l in ctx[:-1]):
        sug = suggest_rule(pending_bash(name, int(slot)))
    return {"q": q[:300], "detail": ctx[:-1][-8:], "opts": opts, "rule": sug}


def slash_list(name):
    out = set()
    for d in (HOME / ".claude/commands", PROJ / name / ".claude/commands"):
        if d.is_dir():
            out |= {"/" + f.stem for f in d.glob("*.md")}
    for d in (HOME / ".claude/skills", PROJ / name / ".claude/skills"):
        if d.is_dir():
            out |= {"/" + f.name for f in d.iterdir() if f.is_dir() or f.suffix == ".md"}
    return sorted(out)


MAX_UP = 15 * 1024 * 1024
IMG_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def save_upload(name, fname, data):
    """Attachment into <project>/.claude-uploads (excluded from git through .git/info/exclude, never .gitignore)."""
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project", ""
    if not data or len(data) > MAX_UP:
        return 400, "file is empty or larger than 15 MB", ""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", pathlib.PurePosixPath(fname.replace("\\", "/")).name)[:80].lstrip(".") or "file"
    d = PROJ / name / ".claude-uploads"
    d.mkdir(exist_ok=True)
    ex = PROJ / name / ".git/info/exclude"
    try:
        cur = ex.read_text() if ex.exists() else ""
        if ".claude-uploads" not in cur:
            ex.parent.mkdir(exist_ok=True)
            ex.write_text(cur + ("" if cur.endswith("\n") or not cur else "\n") + ".claude-uploads/\n")
    except OSError:
        pass
    p = d / f"{time.strftime('%Y%m%d-%H%M%S')}-{base}"
    p.write_bytes(data)
    return 200, "uploaded", str(p)


def git_dir(name, slot=1):
    """The window's own directory when it runs inside a worktree of the project, else the project."""
    d = (window_status().get(_slot_name(name, slot if isinstance(slot, int) and 1 <= slot <= 99 else 1)) or {}).get("dir", "")
    wt = PROJ / name / ".claude/worktrees"
    try:
        if d and pathlib.Path(d).resolve().parent == wt.resolve() and pathlib.Path(d).is_dir():
            return pathlib.Path(d)
    except Exception:
        pass
    return PROJ / name


def git_panel(name, diff=False, slot=1):
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return None
    g = lambda *a, **k: run("git", "-C", str(git_dir(name, slot)), *a, **k)
    st = g("status", "--porcelain=v1", "-b").stdout.splitlines()
    out = {"branch": st[0][3:] if st else "", "files": st[1:61], "log": g("log", "--oneline", "-n", "5").stdout.splitlines()}
    if diff:
        out["diff"] = (g("diff", "HEAD", "--stat", "-p", timeout=20).stdout)[:40000]
    return out


def git_commit(name, msg, slot=1):
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project"
    msg = "\n".join(l for l in msg.strip().splitlines() if not re.match(r"(?i)\s*co-authored-by:|.*generated with", l)).strip()
    if not msg:
        return 400, "write a commit message"
    g = lambda *a, **k: run("git", "-C", str(git_dir(name, slot)), *a, **k)
    g("add", "-A")
    r = g("commit", "-m", msg, timeout=30)
    return (200, "committed") if r.returncode == 0 else (409, (r.stdout + r.stderr).strip()[-200:] or "nothing to commit")


def git_push(name, slot=1):
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project"
    d = git_dir(name, slot)
    r = run("git", "-C", str(d), *(["push", "-u", "origin", "HEAD"] if d != PROJ / name else ["push"]), timeout=60)
    return (200, "pushed") if r.returncode == 0 else (500, (r.stderr or r.stdout).strip()[-200:])


def extras(name):
    """Read-only list of MCP servers, skills and hooks. Commands, arguments and env are never shown, only names and types."""
    out = {"mcp": [], "skills": [], "hooks": []}
    try:
        cj = json.loads((HOME / ".claude.json").read_text())
        for n, v in (cj.get("mcpServers") or {}).items():
            out["mcp"].append({"n": n, "where": "user", "t": v.get("type", "stdio")})
        for n, v in ((cj.get("projects") or {}).get(str(PROJ / name), {}).get("mcpServers") or {}).items():
            out["mcp"].append({"n": n, "where": "project (local)", "t": v.get("type", "stdio")})
    except Exception:
        pass
    try:
        for n, v in (json.loads((PROJ / name / ".mcp.json").read_text()).get("mcpServers") or {}).items():
            out["mcp"].append({"n": n, "where": ".mcp.json", "t": v.get("type", "stdio")})
    except Exception:
        pass
    for base, lab in ((HOME / ".claude/skills", "user"), (PROJ / name / ".claude/skills", "project")):
        if base.is_dir():
            out["skills"] += [{"n": f.name, "where": lab} for f in sorted(base.iterdir()) if f.is_dir()]
    try:
        for ev, arr in (json.loads(SETTINGS.read_text()).get("hooks") or {}).items():
            for e in arr:
                for h in e.get("hooks", []):
                    out["hooks"].append({"ev": ev, "m": e.get("matcher", ""), "c": os.path.basename(str(h.get("command", "")).split()[0]) if h.get("command") else h.get("type", "")})
    except Exception:
        pass
    return out


NTFY_WAIT = 300
_notified = {}


TOKENS = {}   # token -> {project, slot, ts, exp}; in memory only, single use, 30 minutes
TOKEN_TTL = 1800


def make_token(proj, slot, ts):
    now = time.time()
    for k in [k for k, v in TOKENS.items() if v["exp"] < now]:
        TOKENS.pop(k, None)
    for k in [k for k, v in TOKENS.items() if v["project"] == proj and v["slot"] == slot]:
        TOKENS.pop(k, None)   # one live token per window
    tok = secrets.token_urlsafe(24)
    TOKENS[tok] = {"project": proj, "slot": slot, "ts": ts, "exp": now + TOKEN_TTL}
    return tok


def approve(tok, action):
    """Answer the permission prompt a push was sent for. Token is consumed on first use; it only works while the same prompt is still open."""
    t = TOKENS.pop(tok, None) if re.fullmatch(r"[A-Za-z0-9_-]{20,64}", tok or "") else None
    if not t or t["exp"] < time.time():
        return 404, "expired or already used"
    name = t["project"] + (f"+{t['slot']}" if t["slot"] > 1 else "")
    st = agent_state(name, True)
    if st.get("state") != "needs" or int(st.get("ts", 0)) != t["ts"]:
        return 409, "that question is no longer open"
    a = ask_info(t["project"], t["slot"])
    if not a or not a["opts"][0]["t"].lower().startswith("yes") or not any(o["t"].lower().startswith("no") for o in a["opts"]):
        return 409, "that question is not a plain yes/no"
    code, msg = send_key(t["project"], t["slot"], "1" if action == "yes" else "Escape")
    return (200, "approved" if action == "yes" else "declined") if code == 200 else (code, msg)


def ntfy(title, body, click="", actions=""):
    try:
        topic = (HOME / "docker/ntfy/topic.txt").read_text().strip()
    except OSError:
        return
    hdr = ["-H", "Title: " + title, "-H", "Tags: speech_balloon"]
    if click:
        hdr += ["-H", "Click: " + click, "-H", "Actions: " + (actions + "; " if actions else "") + "view, Open, " + click]
    run("curl", "-s", "-m", "10", "-o", "/dev/null", *hdr, "-d", body, f"http://127.0.0.1:8083/{topic}", timeout=15)


def watcher():
    """Push to ntfy when a window has waited in 'needs' for 5 minutes, or finished a task that ran for 5+ minutes."""
    seen = {}
    first = True
    while True:
        try:
            live = sessions()
            for f in STATE.glob("*.json"):
                n = f.stem
                s_ = f"p-{n}"
                if s_ not in live:
                    seen.pop(n, None)
                    continue
                try:
                    d = json.loads(f.read_text())
                except Exception:
                    continue
                st, ts = d.get("state"), int(d.get("ts", 0))
                proj, _, slot = n.partition("+")
                url = f"https://claude.lab/p/{proj}" + (f"?w={slot}" if slot else "")
                label = proj + (f" #{slot}" if slot else "")
                prev = seen.get(n)
                if first:
                    _notified[(n, ts)] = True
                if st == "needs" and time.time() - ts >= NTFY_WAIT and not _notified.get((n, ts)):
                    _notified[(n, ts)] = True
                    acts = ""
                    try:
                        a = ask_info(proj, int(slot) if slot else 1)
                        if a and a["opts"][0]["t"].lower().startswith("yes") and any(o["t"].lower().startswith("no") for o in a["opts"]):
                            tok = make_token(proj, int(slot) if slot else 1, ts)
                            base = f"https://claude.lab/a/{tok}"
                            acts = f"http, Yes, {base}/yes, method=POST, clear=true; http, No, {base}/no, method=POST, clear=true"
                            body = f"{label}: {a['q']}"[:200]
                    except Exception:
                        pass
                    ntfy("Claude is waiting", body if acts else f"{label} has needed your answer for 5 minutes.", url, acts)
                if st == "idle" and prev and prev[0] == "working" and ts - prev[1] >= NTFY_WAIT and not _notified.get((n, ts)):
                    _notified[(n, ts)] = True
                    ntfy("Claude finished", f"{label} is done after {(ts - prev[1]) // 60} min.", url)
                if not prev or prev[0] != st or prev[1] != ts:
                    seen[n] = (st, ts)
            first = False
            if len(_notified) > 500:
                _notified.clear()
        except Exception:
            pass
        time.sleep(20)


def send_key(name, slot, key):
    s = window_name(name, slot)
    if not s:
        return 404, "no running window"
    if key not in KEYS:
        return 400, "key not allowed"
    r = run("tmux", "send-keys", "-t", f"={s}:", KEYS[key])
    return (200, "sent") if r.returncode == 0 else (500, r.stderr[:200])


def send_cmd(name, slot, cmd):
    s = window_name(name, slot)
    if not s:
        return 404, "no running window"
    cmd = cmd.strip()
    if not CMD_OK.match(cmd):
        return 400, "command not allowed"
    if agent_state(name if slot == 1 else f"{name}+{slot}", True)["state"] != "idle":
        return 409, "the agent is busy; try again when it is idle"
    run("tmux", "load-buffer", "-b", "claude-cmd", "-", input=cmd)
    r = run("tmux", "paste-buffer", "-p", "-d", "-b", "claude-cmd", "-t", f"={s}:")
    if r.returncode:
        return 500, r.stderr[:200]
    time.sleep(0.4)
    run("tmux", "send-keys", "-t", f"={s}:", "Enter")
    return 200, "sent"


def new_chat(name, text, worktree=False):
    """Fresh conversation with a first message: the main window if no agent runs there, otherwise the next free +N window."""
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project", 1
    text = text.replace("\r", "").strip()
    if not text or len(text) > 8000:
        return 400, "write something first (max 8000 characters)", 1
    if not trusted(name):
        return 409, "open this project once and answer Claude's folder-trust question; after that chats can be started from here", 1
    oid = "%x" % int(time.time() * 1000)
    outbox_log({"id": oid, "ts": int(time.time()), "project": name, "slot": 0, "text": text, "status": "pending", "kind": "newchat"})
    live = sessions()
    slot = 1
    if f"p-{name}" in live:
        slot = 2
        while f"p-{name}+{slot}" in live:
            slot += 1
    s = f"p-{name}" + (f"+{slot}" if slot > 1 else "")
    wt = None
    if worktree:
        wt = "chat-" + time.strftime("%m%d-%H%M%S")
        exclude_worktrees(name)
    r = run("tmux", "new-session", "-d", "-s", s, "-c", str(PROJ / name), "--", *start_cmd(name, text, None, wt))
    outbox_log({"id": oid, "ts": int(time.time()), "project": name, "slot": 0, "status": "sent" if r.returncode == 0 else "failed", "error": r.stderr[:100]})
    return (200, "started", slot) if r.returncode == 0 else (500, r.stderr[:200], slot)


WAKE = HOME / ".claude/state/wake.json"
WAKE_CAP = 5          # chats a schedule may start per day (each one costs tokens)
WAKE_LOCK = threading.Lock()


def _wake_load():
    try:
        d = json.loads(WAKE.read_text())
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _wake_save(d):
    WAKE.parent.mkdir(parents=True, exist_ok=True)
    tmp = WAKE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d))
    tmp.replace(WAKE)


def wake_list():
    with WAKE_LOCK:
        d = _wake_load()
    return {"items": sorted(d.get("items", []), key=lambda x: x["at"]), "cap": WAKE_CAP, "fired_today": d.get("fired", {}).get(time.strftime("%Y-%m-%d"), 0)}


def wake_add(name, text, at):
    """Schedule one new chat with a first message at epoch `at` (one-shot)."""
    text = str(text).replace("\r", "").strip()
    if not NAME.match(name) or not (PROJ / name / ".git").exists():
        return 404, "unknown project"
    if not text or len(text) > 4000:
        return 400, "write the message first (max 4000 characters)"
    if not isinstance(at, (int, float)) or at < time.time() + 30 or at > time.time() + 30 * 86400:
        return 400, "pick a time between 1 minute and 30 days from now"
    with WAKE_LOCK:
        d = _wake_load()
        items = d.setdefault("items", [])
        if len(items) >= 20:
            return 409, "20 schedules already waiting; delete one first"
        items.append({"id": "%x" % int(time.time() * 1000), "project": name, "text": text, "at": int(at)})
        _wake_save(d)
    return 200, "scheduled"


def wake_del(wid):
    with WAKE_LOCK:
        d = _wake_load()
        n = len(d.get("items", []))
        d["items"] = [x for x in d.get("items", []) if x.get("id") != wid]
        _wake_save(d)
    return (200, "deleted") if len(d["items"]) < n else (404, "not found")


def wake_loop():
    """Every 30 s start the due schedules, at most WAKE_CAP per day. A due one past the cap waits for tomorrow."""
    while True:
        time.sleep(30)
        try:
            with WAKE_LOCK:
                d = _wake_load()
                today = time.strftime("%Y-%m-%d")
                fired = d.setdefault("fired", {})
                for k in [k for k in fired if k != today]:
                    del fired[k]
                due = sorted([x for x in d.get("items", []) if x["at"] <= time.time()], key=lambda x: x["at"])
                keep = [x for x in d.get("items", []) if x not in due]
                for x in due:
                    if fired.get(today, 0) >= WAKE_CAP:
                        keep.append(x)
                        continue
                    code, msg, _ = new_chat(x["project"], x["text"], False)
                    if code == 200 or time.time() - x["at"] > 3600:
                        fired[today] = fired.get(today, 0) + (code == 200)
                    else:
                        keep.append(x)   # retry (e.g. folder not trusted yet) for up to 1 h, then drop
                d["items"] = keep
                _wake_save(d)
        except Exception:
            pass


def close_window(name, slot):
    if not NAME.match(name) or not isinstance(slot, int) or not 1 <= slot <= 99:
        return 400, "bad window"
    r = run("tmux", "kill-session", "-t", f"=p-{name}" + (f"+{slot}" if slot > 1 else ""))
    return (200, "closed") if r.returncode == 0 else (404, "no such window")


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
        if self.path.split("?")[0] == "/api/chat":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            g = lambda k, d="": (q.get(k) or [d])[0]
            try:
                slot = int(g("w", "1"))
            except ValueError:
                slot = 1
            code, body = read_chat(g("project"), slot, g("resume") or None)
            return self.reply(code, body)
        if self.path.split("?")[0] in ("/api/git", "/api/extras"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            nm = (q.get("project") or [""])[0]
            if not NAME.match(nm):
                return self.reply(400, {"error": "bad project"})
            if self.path.startswith("/api/extras"):
                return self.reply(200, extras(nm))
            try:
                sl = int((q.get("w") or ["1"])[0])
            except ValueError:
                sl = 1
            g = git_panel(nm, (q.get("diff") or [""])[0] == "1", sl)
            return self.reply(200 if g else 404, g or {"error": "unknown project"})
        if self.path.split("?")[0] == "/api/upload":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            nm, f = (q.get("project") or [""])[0], (q.get("f") or [""])[0]
            ct = IMG_TYPES.get(pathlib.PurePosixPath(f).suffix.lower())
            if not NAME.match(nm) or not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", f) or f.startswith(".") or not ct:
                return self.reply(400, {"error": "bad request"})
            p = PROJ / nm / ".claude-uploads" / f
            try:
                b = p.read_bytes()
            except OSError:
                return self.reply(404, {"error": "not found"})
            self.send_response(200)
            self.send_header("Content-Type", ct)
            self.send_header("Cache-Control", "private, max-age=86400")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.path.split("?")[0] in ("/api/ask", "/api/slash"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            nm = (q.get("project") or [""])[0]
            if not NAME.match(nm):
                return self.reply(400, {"error": "bad project"})
            if self.path.startswith("/api/slash"):
                return self.reply(200, {"items": slash_list(nm)})
            try:
                sl = int((q.get("w") or ["1"])[0])
            except ValueError:
                sl = 1
            return self.reply(200, {"ask": ask_info(nm, sl)})
        if self.path.split("?")[0] == "/api/todos":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self.reply(*todos_get((q.get("key") or [""])[0]))
        if self.path.split("?")[0] == "/api/wake":
            return self.reply(200, wake_list())
        if self.path.split("?")[0] in ("/api/toolout", "/api/handoff", "/api/rules"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            g = lambda k, d="": (q.get(k) or [d])[0]
            try:
                slot = int(g("w", "1"))
            except ValueError:
                slot = 1
            if self.path.startswith("/api/rules"):
                return self.reply(200 if NAME.match(g("project")) else 400, {"rules": list_rules(g("project"))} if NAME.match(g("project")) else {"error": "bad project"})
            if self.path.startswith("/api/handoff"):
                code, body = handoff(g("project"), slot, g("resume") or None)
            else:
                code, body = tool_output(g("project"), slot, g("resume") or None, g("id"))
            return self.reply(code, body)
        if self.path.split("?")[0] == "/api/search":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self.reply(200, {"items": search_chats((q.get("q") or [""])[0])})
        if self.path.split("?")[0] == "/api/trash":
            arch = [{"project": p.name, "id": c["id"], "title": c["title"], "ts": c["ts"]}
                    for p in PROJ.iterdir() if (p / ".git").exists() and NAME.match(p.name)
                    for c in recent_chats(p.name, 1000, True) if c["arch"]]
            return self.reply(200, {"items": trash_list(), "arch": sorted(arch, key=lambda x: -x["ts"])})
        if self.path.split("?")[0] == "/api/chats":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            nm = (q.get("project") or [""])[0]
            return self.reply(200, {"items": recent_chats(nm, 200, True) if NAME.match(nm) else []})
        if self.path.split("?")[0] == "/api/settings":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self.reply(200, ctx_setting((q.get("model") or [""])[0]))
        if self.path.split("?")[0] == "/api/outbox":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                sl = int((q.get("w") or ["1"])[0])
            except ValueError:
                sl = 1
            return self.reply(200, {"items": outbox_recent((q.get("project") or [""])[0], sl)})
        pw = {"/manifest.webmanifest": "application/manifest+json", "/icon.svg": "image/svg+xml", "/icon-192.png": "image/png", "/icon-512.png": "image/png", "/apple-touch-icon.png": "image/png", "/geist.woff2": "font/woff2"}
        if self.path in pw and (HERE / "static" / self.path[1:]).exists():
            return self.reply(200, (HERE / "static" / self.path[1:]).read_bytes(), pw[self.path])
        if self.path == "/" or re.fullmatch(r"/p/[A-Za-z0-9_-]+", self.path.split("?")[0]):
            return self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        m_ = re.fullmatch(r"/a/([A-Za-z0-9_-]+)/(yes|no)", self.path)
        if m_:
            code, msg = approve(m_.group(1), m_.group(2))
            return self.reply(code, {"ok": code == 200, "message": msg})
        if self.path.startswith("/api/upload?"):
            origin = self.headers.get("Origin")
            if self.headers.get("X-Requested-With") != "claude-projects" or (origin and not origin.endswith("://claude.lab")):
                return self.reply(403, {"error": "forbidden"})
            try:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                n = int(self.headers.get("Content-Length", 0))
                if n > MAX_UP:
                    return self.reply(413, {"ok": False, "message": "larger than 15 MB"})
                code, msg, path = save_upload((q.get("project") or [""])[0], (q.get("name") or ["file"])[0], self.rfile.read(n))
            except Exception as e:
                code, msg, path = 400, str(e)[:100], ""
            return self.reply(code, {"ok": code == 200, "message": msg, "path": path})
        if self.path not in ("/api/gitcommit", "/api/gitpush", "/api/task", "/api/close", "/api/newchat", "/api/key", "/api/cmd", "/api/mode", "/api/autocompact", "/api/defaults", "/api/chatmeta", "/api/chatorder", "/api/uiorder", "/api/qdel", "/api/qedit", "/api/chatdelete", "/api/trashrestore", "/api/allow", "/api/rulerm", "/api/wakeadd", "/api/wakedel", "/api/todos"):
            return self.reply(404, {"error": "not found"})
        origin = self.headers.get("Origin")
        if self.headers.get("X-Requested-With") != "claude-projects" or (origin and not origin.endswith("://claude.lab")):
            return self.reply(403, {"error": "forbidden"})
        try:
            d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 20000)))
            if self.path == "/api/close":
                code, msg = close_window(str(d.get("project", "")), d.get("slot"))
            elif self.path == "/api/gitcommit":
                code, msg = git_commit(str(d.get("project", "")), str(d.get("message", "")), d.get("slot", 1))
            elif self.path == "/api/gitpush":
                code, msg = git_push(str(d.get("project", "")), d.get("slot", 1))
            elif self.path == "/api/todos":
                code, msg = todos_set(str(d.get("key", "")), d.get("items"))
                return self.reply(code, {"ok": code == 200, "message": msg})
            elif self.path == "/api/chatmeta":
                code, msg = chat_set(str(d.get("project", "")), str(d.get("id", "")), d)
            elif self.path == "/api/chatorder":
                code, msg = chat_order(str(d.get("project", "")), d.get("ids"))
            elif self.path == "/api/qdel":
                code, msg = q_change(str(d.get("project", "")), d.get("slot", 1), d.get("id"))
            elif self.path == "/api/qedit":
                code, msg = q_change(str(d.get("project", "")), d.get("slot", 1), d.get("id"), d.get("text", ""))
            elif self.path == "/api/uiorder":
                code, msg = ui_order(str(d.get("group", "")), d.get("keys"))
            elif self.path == "/api/trashrestore":
                code, msg = trash_restore(str(d.get("project", "")), str(d.get("id", "")))
            elif self.path == "/api/chatdelete":
                code, msg = chat_delete(str(d.get("project", "")), str(d.get("id", "")))
            elif self.path == "/api/mode":
                code, msg = set_mode(str(d.get("project", "")), d.get("slot", 1), str(d.get("mode", "")))
            elif self.path == "/api/autocompact":
                code, msg = set_autocompact(str(d.get("model", "")), d.get("value"))
            elif self.path == "/api/defaults":
                code, msg = set_defaults(str(d.get("project", "")), d)
            elif self.path == "/api/key":
                code, msg = send_key(str(d.get("project", "")), d.get("slot", 1), str(d.get("key", "")))
            elif self.path == "/api/cmd":
                code, msg = send_cmd(str(d.get("project", "")), d.get("slot", 1), str(d.get("cmd", "")))
            elif self.path == "/api/allow":
                code, msg = allow_rule(str(d.get("project", "")), d.get("slot", 1), str(d.get("rule", "")), str(d.get("scope", "")))
                if code == 200 and agent_state(str(d.get("project", "")) if d.get("slot", 1) == 1 else f"{d.get('project')}+{d.get('slot')}", True)["state"] == "needs":
                    send_key(str(d.get("project", "")), d.get("slot", 1), "1")   # answer this one prompt with the plain yes
            elif self.path == "/api/wakeadd":
                code, msg = wake_add(str(d.get("project", "")), d.get("text", ""), d.get("at"))
            elif self.path == "/api/wakedel":
                code, msg = wake_del(str(d.get("id", "")))
            elif self.path == "/api/rulerm":
                code, msg = remove_rule(str(d.get("project", "")), str(d.get("rule", "")), str(d.get("scope", "")))
            elif self.path == "/api/newchat":
                code, msg, slot = new_chat(str(d.get("project", "")), str(d.get("text", "")), bool(d.get("worktree")))
                return self.reply(code, {"ok": code == 200, "message": msg, "slot": slot})
            else:
                code, msg = send_task(str(d.get("project", "")), str(d.get("text", "")), d.get("slot", 1), d.get("resume") or None, bool(d.get("worktree")))
        except Exception as e:
            code, msg = 400, str(e)[:100]
        self.reply(code, {"ok": code == 200, "message": msg})

    def log_message(self, *a):
        pass


if not os.environ.get("CLAUDE_NO_WATCHER"):
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=q_drain, daemon=True).start()
    threading.Thread(target=wake_loop, daemon=True).start()
ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
