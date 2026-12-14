#!/usr/bin/env python3
"""notes-web: browser notepad (sticky notes) for the phone, one more client of the notes-sync hub.

It never touches the hub's database. Like a computer's notes-sync.py it posts to the hub's /v1/sync with its own
bearer token (client name "web"), replays the hub's ordered op log with the real operations from notes-ctl.py
(notes_ctl.py is a copy: refresh it whenever notes-ctl.py's operations change) and shows the result.

GET  /api/state?since=N   -> {"seq": N, "tabs": [...], "notes": [...]}  or {"seq": N, "same": true}
POST /api/ops  [ops...]   -> state + {"errors": [...]}   (JSON only; each op is checked against the current notes
                             first and only the ones that apply go to the hub, like notes-ctl apply_ops does)
Auth is nginx + Authentik in front of this (127.0.0.1 only).
"""
import copy, importlib.util, json, os, secrets, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("nc", os.path.join(HERE, "notes_ctl.py"))
nc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nc)

HUB = os.environ.get("HUB_URL", "http://127.0.0.1:8094/v1/sync")
TOKEN = os.environ["HUB_TOKEN"]
CLIENT = os.environ.get("HUB_CLIENT", "web")
PORT = int(os.environ.get("PORT", "8095"))
STATIC = os.path.join(HERE, "static")
TYPES = {".html": "text/html; charset=utf-8", ".json": "application/manifest+json", ".png": "image/png",
         ".svg": "image/svg+xml", ".js": "text/javascript"}

LOCK = threading.Lock()
STATE = {"data": {"version": 1, "rev": 0, "tabs": [{"id": nc.TASKS, "name": "Tasks"}], "notes": []}, "seq": 0}


def replay(data, ops):
    """Same rules as notes-sync.py replay(): snapshot seeds, a stale or bad op is skipped."""
    for o in ops:
        if o.get("op") == "snapshot":
            data["tabs"] = copy.deepcopy(o["tabs"])
            data["notes"] = copy.deepcopy(o["notes"])
            continue
        try:
            nc.OPS[o["op"]](data, o)
        except (nc.NotesError, KeyError, ValueError):
            pass


def post_hub(ops):
    body = json.dumps({"client": CLIENT, "since": STATE["seq"], "ops": ops}).encode()
    req = urllib.request.Request(HUB, body, {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        out = json.load(r)
    replay(STATE["data"], [x["op"] for x in out["ops"]])
    STATE["seq"] = out["last"]


def public():
    d = STATE["data"]
    return {"seq": STATE["seq"], "tabs": d["tabs"], "notes": d["notes"]}


def stamp(o):
    o.setdefault("at", int(time.time()))
    if o["op"] == "add":
        o.setdefault("id", nc.new_id())
        o.setdefault("created", int(time.time()))
    elif o["op"] == "tab_add":
        o.setdefault("id", nc.new_id("t"))
    return o


def submit(ops):
    errors, ok = [], []
    with LOCK:
        post_hub([])                                   # latest first, so the checks see the same notes as everyone
        probe = copy.deepcopy(STATE["data"])
        for o in ops:
            try:
                if not isinstance(o, dict) or o.get("op") not in nc.OPS:
                    raise nc.NotesError("unknown operation")
                o = stamp(o)
                nc.OPS[o["op"]](probe, o)
                ok.append(o)
            except (nc.NotesError, KeyError, ValueError, TypeError) as e:
                errors.append(f"{o.get('op') if isinstance(o, dict) else '?'}: {e}")
        if ok:
            post_hub(ok)
        out = public()
    out["errors"] = errors
    return out


class H(BaseHTTPRequestHandler):
    server_version = "notes-web"

    def _send(self, code, body, ctype="application/json", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/api/state":
            try:
                with LOCK:
                    post_hub([])
                    out = public()
            except OSError as e:
                return self._send(502, {"error": f"hub unreachable: {e}"})
            if f"since={out['seq']}" in query.split("&"):
                return self._send(200, {"seq": out["seq"], "same": True})
            return self._send(200, out)
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.realpath(os.path.join(STATIC, name))
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            return self._send(404, {"error": "not found"})
        with open(full, "rb") as f:
            self._send(200, f.read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def do_POST(self):
        if self.path != "/api/ops" or "application/json" not in self.headers.get("Content-Type", ""):
            return self._send(400, {"error": "bad request"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 1_000_000:
                return self._send(413, {"error": "too large"})
            ops = json.loads(self.rfile.read(n) or b"[]")
            if not isinstance(ops, list):
                raise ValueError("ops must be a list")
            self._send(200, submit(ops))
        except (ValueError, KeyError) as e:
            self._send(400, {"error": str(e)})
        except OSError as e:
            self._send(502, {"error": f"hub unreachable: {e}"})

    def log_message(self, fmt, *args):
        import sys
        sys.stderr.write("%s\n" % (fmt % args))


if __name__ == "__main__":
    with LOCK:
        post_hub([])
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
