#!/usr/bin/env python3
"""notes-sync server: an append-only log of note operations, kept in SQLite.

Clients (the notepad on each computer) send the operations they applied locally and get back every
operation the server has accepted since the sequence number they last saw. Replaying that one log in
order gives every computer the same notes. The server never interprets an operation (it only stores it),
so it needs no knowledge of the notes format.

POST /v1/sync   {"client": "desktop", "since": 12, "ops": [{...}, ...]}
                -> {"last": 15, "ops": [{"seq": 13, "client": "laptop", "op": {...}}, ...]}
                An op {"op": "snapshot", ...} seeds an EMPTY log (first computer); otherwise it is refused (409).
GET  /health    -> ok (no token)
Auth: "Authorization: Bearer <token>"; tokens are lines "name:token" in TOKENS (the name is the client name).
"""
import hmac, json, os, sqlite3, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("NOTES_DB", "/data/notes.db")
TOKENS = os.environ.get("NOTES_TOKENS", "/data/tokens")
PORT = int(os.environ.get("PORT", "8094"))
MAX_BODY = 8 * 1024 * 1024


def db():
    c = sqlite3.connect(DB, timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS ops (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL,"
              " client TEXT NOT NULL, op TEXT NOT NULL)")
    return c


def client_for(header):
    """Client name for a bearer token, or None. Constant-time compare."""
    if not header or not header.startswith("Bearer "):
        return None
    given = header[7:].strip()
    try:
        lines = open(TOKENS, encoding="utf-8").read().splitlines()
    except OSError:
        return None
    found = None
    for line in lines:
        name, _, tok = line.strip().partition(":")
        if name and tok and hmac.compare_digest(tok, given):
            found = name
    return found


def sync(client, since, ops):
    c = db()
    try:
        c.execute("BEGIN IMMEDIATE")
        empty = c.execute("SELECT COUNT(*) FROM ops").fetchone()[0] == 0
        for o in ops:
            if not isinstance(o, dict) or not isinstance(o.get("op"), str):
                raise ValueError("bad op")
            if o["op"] == "snapshot" and not empty:
                c.execute("ROLLBACK")
                return 409, {"error": "server already has notes; join instead of seeding"}
            c.execute("INSERT INTO ops (ts, client, op) VALUES (?,?,?)",
                      (int(time.time()), client, json.dumps(o, ensure_ascii=False)))
            empty = False
        rows = c.execute("SELECT seq, client, op FROM ops WHERE seq > ? ORDER BY seq", (since,)).fetchall()
        c.execute("COMMIT")
        last = rows[-1][0] if rows else since
        return 200, {"last": last, "ops": [{"seq": s, "client": cl, "op": json.loads(op)} for s, cl, op in rows]}
    finally:
        c.close()


class H(BaseHTTPRequestHandler):
    server_version = "notes-sync"

    def _send(self, code, obj, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            c = db()
            n = c.execute("SELECT COUNT(*) FROM ops").fetchone()[0]
            c.close()
            return self._send(200, f"ok {n} ops\n".encode(), "text/plain")
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/v1/sync":
            return self._send(404, {"error": "not found"})
        client = client_for(self.headers.get("Authorization"))
        if not client:
            return self._send(401, {"error": "bad token"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > MAX_BODY:
                return self._send(413, {"error": "too large"})
            req = json.loads(self.rfile.read(n) or b"{}")
            since = int(req.get("since", 0))
            ops = req.get("ops", [])
            if not isinstance(ops, list):
                raise ValueError("ops must be a list")
            code, out = sync(client, since, ops)
        except (ValueError, KeyError) as e:
            return self._send(400, {"error": str(e)})
        self._send(code, out)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    db().close()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
