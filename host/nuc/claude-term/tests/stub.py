"""Stub of the claude.lab API for the browser regression test: python3 stub.py <index.html> <port>."""
import http.server, json, sys, time, urllib.parse
SRC, PORT = sys.argv[1], int(sys.argv[2])
HERE = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
POSTS = []
TODOS = {}
def proj(n, extra):
    return {"name": n, "branch": "main", "dirty": 0, "running": True, "trusted": True, "state": "idle", "since": 0, "prompt": "", "status": None,
            "sum": "", "mode": "auto", "defaults": {}, "wname": "", "extra": extra,
            "chats": [{"id": "11111111-1111-1111-1111-11111111111%d" % len(n), "ts": 1, "title": "old " + n, "named": False, "pin": False, "arch": False, "order": 0, "wt": False, "sum": ""}]}
W2 = {"slot": 2, "state": "idle", "since": 0, "prompt": "", "status": None, "mode": "auto", "sum": "", "wname": ""}
D = {"names": {}, "usage": None, "notes": [], "uiorder": {}, "projects": [proj("alpha", [W2]), proj("beta", [])], "desktop_only": [], "now": 2000000000}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def send(s, b, t="application/json"):
        s.send_response(200); s.send_header("Content-Type", t); s.end_headers(); s.wfile.write(b.encode())
    def do_POST(s):
        n = int(s.headers.get("Content-Length", 0)); body = s.rfile.read(n).decode()
        POSTS.append([s.path, body])
        if s.path == "/api/todos":
            d = json.loads(body); TODOS[d["key"]] = d["items"]; return s.send(json.dumps({"ok": True, "message": "saved"}))
        if s.path == "/api/task" and "FAILME" in body:
            return s.send(json.dumps({"ok": False, "message": "boom"}))
        s.send(json.dumps({"ok": True, "message": "started"}))
    def do_GET(s):
        p, _, q = s.path.partition("?"); qs = urllib.parse.parse_qs(q)
        if p.startswith("/p/") or p == "/":
            return s.send(open(SRC).read() + open(HERE + "/browser.js").read(), "text/html")
        if p == "/api/projects": return s.send(json.dumps(D))
        if p == "/api/todos": return s.send(json.dumps({"items": TODOS.get(qs.get("key", [""])[0], [])}))
        if p == "/__posts": return s.send(json.dumps(POSTS))
        if p == "/api/chat":
            pr = qs.get("project", [""])[0]
            if pr == "alpha": time.sleep(1.2)   # slow answer: must not be drawn after you left
            msgs = [{"r": "system", "k": "note", "t": "Compacted. Saved 5 tokens (9 to 4)."}, {"r": "assistant", "k": "text", "t": "MSG-" + pr}]
            return s.send(json.dumps({"messages": msgs, "mtime": 1, "file": "chat-" + pr, "queued": []}))
        s.send(json.dumps({"items": [], "output": ""}))
http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
