#!/usr/bin/env python3
"""drop: shared inbox. Send a file, text or link from any device, it shows up on all the others. Stored on the NUC.

Storage (DROP_DIR, default /data):  files/<id>/<name>   index.json   tmp/
API (JSON unless noted), served on 127.0.0.1 only; nginx adds the auth:
  GET    /health                        -> ok (no auth, for the container healthcheck)
  GET    /api/items?since=N&wait=S      -> {"seq", "items": [...]} ; if nothing is newer than N it waits up to S seconds (max 25)
                                           and then answers {"seq", "same": true}
  POST   /api/file                      raw body = the file; headers X-Filename (percent-encoded), X-Device. Content-Length required
  POST   /api/text                      {"text": "...", "device": "..."}  (a lone http(s) URL becomes a link item)
  GET    /api/file/<id>[?inline=1]      download (Range supported); inline only for images/video/audio/pdf/plain text
  POST   /api/items/<id>/pin            {"pinned": true|false}
  DELETE /api/items/<id>
Auth: either "Authorization: Bearer <token>" (tokens in DROP_TOKENS="iphone:abc,desktop:def") or the header
"X-Via-Sso: 1", which nginx sets only behind Authentik and always overwrites. Changes made with the SSO header also
need "X-Drop: 1" (the page sends it) so a foreign web page cannot post through the user's session.
"""
import hmac, json, mimetypes, os, re, secrets, shutil, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
DATA = os.environ.get("DROP_DIR", "/data")
FILES = os.path.join(DATA, "files")
TMP = os.path.join(DATA, "tmp")
INDEX = os.path.join(DATA, "index.json")
PORT = int(os.environ.get("PORT", "8098"))
HOST = os.environ.get("HOST", "127.0.0.1")
MAX_BYTES = int(float(os.environ.get("DROP_MAX_GB", "5")) * 1024 ** 3)
KEEP_DAYS = float(os.environ.get("DROP_KEEP_DAYS", "30"))      # 0 = keep forever; pinned items are always kept
MAX_TEXT = 100_000
TOKENS = {}
for part in os.environ.get("DROP_TOKENS", "").split(","):
    if ":" in part:
        n, t = part.strip().split(":", 1)
        if n and len(t) >= 16:
            TOKENS[n] = t

STATIC_TYPES = {".html": "text/html; charset=utf-8", ".json": "application/manifest+json", ".png": "image/png",
                ".svg": "image/svg+xml", ".js": "text/javascript", ".css": "text/css"}
INLINE_OK = ("image/png", "image/jpeg", "image/gif", "image/webp", "image/heic", "image/avif", "application/pdf",
             "text/plain", "audio/", "video/")
URL_RE = re.compile(r"^https?://\S+$", re.I)

COND = threading.Condition()
STATE = {"seq": 0, "items": []}


# ---------- storage ----------
def load():
    try:
        with open(INDEX, encoding="utf-8") as f:
            d = json.load(f)
        STATE["seq"], STATE["items"] = int(d["seq"]), list(d["items"])
    except FileNotFoundError:
        pass


def save_locked():
    """Caller holds COND. Atomic replace so a crash never leaves a half-written index."""
    tmp = INDEX + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"seq": STATE["seq"], "items": STATE["items"]}, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, INDEX)


def commit(mutate):
    with COND:
        out = mutate(STATE["items"])
        STATE["seq"] += 1
        save_locked()
        COND.notify_all()
        return out


def fix_header(raw):
    """http.server decodes header bytes as latin-1; a client that sent raw UTF-8 gets it back, percent-encoding is undone."""
    raw = raw or ""
    try:
        raw = raw.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass
    return urllib.parse.unquote(raw)


def clean_name(raw):
    name = fix_header(raw)
    name = re.sub(r"[\x00-\x1f\x7f<>:\"|?*\\/]", "_", name).strip(" .")
    while len(name.encode()) > 200:
        name = name[:-1]
    return name or "file"


def clean_device(raw, default="web"):
    d = re.sub(r"[^\w .-]", "", fix_header(raw if isinstance(raw, str) else ""))[:30].strip()
    return d or default


def item_dir(iid):
    if not re.fullmatch(r"[0-9a-f]{12}", iid):
        return None
    return os.path.join(FILES, iid)


def find(iid):
    for it in STATE["items"]:
        if it["id"] == iid:
            return it
    return None


def remove_files(iid):
    d = item_dir(iid)
    if d:
        shutil.rmtree(d, ignore_errors=True)


def expire_once():
    cutoff = time.time() - KEEP_DAYS * 86400

    def mut(items):
        gone = [i for i in items if not i.get("pinned") and i.get("created", 0) < cutoff]   # decided under the lock
        ids = {i["id"] for i in gone}
        items[:] = [i for i in items if i["id"] not in ids]
        return ids
    ids = commit(mut)
    for iid in ids:
        remove_files(iid)


def expire_loop():
    while True:
        time.sleep(3600)
        if KEEP_DAYS <= 0:
            continue
        try:
            expire_once()
        except Exception as e:                 # one bad record must not stop expiry for good
            print("expire failed:", e, file=sys.stderr)


# ---------- http ----------
class H(BaseHTTPRequestHandler):
    server_version = "drop"
    protocol_version = "HTTP/1.1"

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _err(self, code, msg):
        self.close_connection = True       # an unread upload body must not be taken for the next request
        self._send(code, {"error": msg})

    def auth(self, mutating):
        """-> device name, or None after answering 401/403."""
        h = self.headers.get("Authorization", "")
        if h.lower().startswith("bearer "):
            given = h[7:].strip()
            for name, tok in TOKENS.items():
                if hmac.compare_digest(given.encode("utf-8", "replace"), tok.encode()):
                    return name
            self._err(401, "bad token")
            return None
        if self.headers.get("X-Via-Sso") == "1":
            if mutating and self.headers.get("X-Drop") != "1":
                self._err(403, "missing X-Drop header")
                return None
            return clean_device(self.headers.get("X-Device"))
        self._err(401, "sign in or send a token")
        return None

    # --- GET
    def do_GET(self):
        path, _, query = self.path.partition("?")
        q = urllib.parse.parse_qs(query)
        if path == "/health":
            return self._send(200, b"ok", "text/plain")
        if self.auth(False) is None:
            return
        if path == "/api/items":
            return self.list_items(q)
        m = re.fullmatch(r"/api/file/([0-9a-f]{12})", path)
        if m:
            return self.download(m.group(1), q.get("inline") == ["1"])
        if path.startswith("/api/"):
            return self._err(404, "not found")
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.realpath(os.path.join(STATIC, name))
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            return self._err(404, "not found")
        with open(full, "rb") as f:
            self._send(200, f.read(), STATIC_TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def list_items(self, q):
        try:
            since = int(q.get("since", ["-1"])[0])
            wait = max(0.0, min(25.0, float(q.get("wait", ["0"])[0])))
        except ValueError:
            return self._err(400, "bad since/wait")
        with COND:
            if wait and since == STATE["seq"]:
                COND.wait_for(lambda: STATE["seq"] != since, timeout=wait)
            if since == STATE["seq"]:
                return self._send(200, {"seq": STATE["seq"], "same": True})
            out = {"seq": STATE["seq"], "items": sorted(STATE["items"], key=lambda i: -i["created"]),
                   "keep_days": KEEP_DAYS, "max_bytes": MAX_BYTES}
        self._send(200, out)

    def download(self, iid, inline):
        with COND:
            it = find(iid)
            it = dict(it) if it else None
        if not it or it["kind"] != "file":
            return self._err(404, "not found")
        full = os.path.join(item_dir(iid), it["name"])
        try:
            size = os.path.getsize(full)
        except OSError:
            return self._err(404, "file missing")
        mime = it.get("mime") or "application/octet-stream"
        safe = inline and mime.startswith(INLINE_OK)
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
        if m and (m.group(1) or m.group(2)) and size:
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            if start > end:
                return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
            code = 206
        quoted = urllib.parse.quote(it["name"])
        hdr = {"Content-Disposition": f"{'inline' if safe else 'attachment'}; filename*=UTF-8''{quoted}",
               "Accept-Ranges": "bytes", "Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff",
               "Cache-Control": "private, max-age=3600"}
        if code == 206:
            hdr["Content-Range"] = f"bytes {start}-{end}/{size}"
        self.send_response(code)
        self.send_header("Content-Type", mime if safe else "application/octet-stream")
        self.send_header("Content-Length", str(max(0, end - start + 1)))
        for k, v in hdr.items():
            self.send_header(k, v)
        self.end_headers()
        try:
            with open(full, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    buf = f.read(min(1 << 20, left))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    left -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    # --- POST / DELETE
    def do_POST(self):
        path = self.path.partition("?")[0]
        dev = self.auth(True)
        if dev is None:
            return
        if path == "/api/file":
            return self.upload(dev)
        if path == "/api/text":
            return self.add_text(dev)
        m = re.fullmatch(r"/api/items/([0-9a-f]{12})/pin", path)
        if m:
            return self.pin(m.group(1))
        self._err(404, "not found")

    def do_DELETE(self):
        dev = self.auth(True)
        if dev is None:
            return
        m = re.fullmatch(r"/api/items/([0-9a-f]{12})", self.path.partition("?")[0])
        if not m:
            return self._err(404, "not found")
        iid = m.group(1)
        with COND:
            if not find(iid):
                return self._send(404, {"error": "not found"})
        remove_files(iid)
        commit(lambda items: items.__setitem__(slice(None), [i for i in items if i["id"] != iid]))
        self._send(200, {"ok": True})

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            n = -1
        if n < 0:
            self._err(411, "Content-Length required")
            return None
        if n > MAX_TEXT + 1000:
            self._err(413, "too large")
            return None
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(d, dict):
                raise ValueError
            return d
        except ValueError:
            self._err(400, "bad JSON")
            return None

    def add_text(self, dev):
        d = self.read_json()
        if d is None:
            return
        text = d.get("text")
        if not isinstance(text, str) or not text.strip():
            return self._err(400, "text required")
        text = text.strip()
        if len(text) > MAX_TEXT:
            return self._err(413, "text too long")
        if self.headers.get("X-Via-Sso") == "1" and not self.headers.get("Authorization"):
            dev = clean_device(d.get("device"), dev)
        kind = "link" if URL_RE.match(text) else "text"
        it = {"id": secrets.token_hex(6), "kind": kind, "name": text[:60].replace("\n", " "), "text": text,
              "size": len(text.encode()), "mime": "text/plain", "device": dev, "created": time.time(), "pinned": False}
        commit(lambda items: items.append(it))
        self._send(201, it)

    def upload(self, dev):
        try:
            n = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            n = -1
        if n < 0:
            return self._err(411, "Content-Length required")
        if n > MAX_BYTES:
            return self._err(413, f"over the {MAX_BYTES // 1024 ** 3} GB limit")
        name = clean_name(self.headers.get("X-Filename"))
        if self.headers.get("X-Via-Sso") == "1" and not self.headers.get("Authorization"):
            dev = clean_device(self.headers.get("X-Device"), dev)
        iid = secrets.token_hex(6)
        os.makedirs(TMP, exist_ok=True)
        tmp = os.path.join(TMP, iid)
        got = 0
        try:
            with open(tmp, "wb") as f:
                while got < n:
                    buf = self.rfile.read(min(1 << 20, n - got))
                    if not buf:
                        break
                    f.write(buf)
                    got += len(buf)
            if got != n:
                os.remove(tmp)
                return self._err(400, "upload cut short")
            os.makedirs(item_dir(iid))
            os.replace(tmp, os.path.join(item_dir(iid), name))
        except OSError as e:
            shutil.rmtree(item_dir(iid), ignore_errors=True)
            try:
                os.remove(tmp)
            except OSError:
                pass
            return self._err(507 if e.errno == 28 else 500, f"cannot store file: {e.strerror}")
        mime = mimetypes.guess_type(name)[0] or self.headers.get("Content-Type", "").split(";")[0].strip() \
            or "application/octet-stream"
        if mime == "application/x-www-form-urlencoded" or "/" not in mime:
            mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        it = {"id": iid, "kind": "file", "name": name, "size": n, "mime": mime, "device": dev,
              "created": time.time(), "pinned": False}
        commit(lambda items: items.append(it))
        self._send(201, it)

    def pin(self, iid):
        d = self.read_json()
        if d is None:
            return
        def mut(items):
            it = find(iid)                     # looked up under the lock: a delete may have won the race
            if it:
                it["pinned"] = bool(d.get("pinned", True))
            return bool(it)
        if not commit(mut):
            return self._send(404, {"error": "not found"})
        self._send(200, {"ok": True})

    def log_message(self, fmt, *args):
        sys.stderr.write("%s\n" % (fmt % args))


def main():
    os.makedirs(FILES, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    for leftover in os.listdir(TMP):             # half-finished uploads from a crash
        try:
            os.remove(os.path.join(TMP, leftover))
        except OSError:
            pass
    load()
    if not TOKENS:
        print("warning: DROP_TOKENS is empty, only the browser (SSO) path works", file=sys.stderr)
    threading.Thread(target=expire_loop, daemon=True).start()
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()


if __name__ == "__main__":
    main()
