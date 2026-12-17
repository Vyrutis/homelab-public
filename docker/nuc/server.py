#!/usr/bin/env python3
"""nuc.lab: settings page for the server itself (idle manager, load guard, watchdog). Runs as uid 1000, no docker access.
It only (a) reads state the root scripts publish, (b) writes /data/config.json (validated) and (c) drops small command files
into /data/cmd that the root daemon nuc-idle validates and executes. Everything is behind Authentik in nginx; POSTs also need
the X-NUC header and a same-origin Origin, and the Host must be one of ALLOWED_HOSTS (DNS-rebinding guard)."""
import json, os, secrets, shutil, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nucconf

DATA = os.environ.get("NUC_DATA", "/data")
STATE = os.environ.get("NUC_STATE", "/state")
REG = os.environ.get("NUC_REG", "/reg/idle-apps.json")
GUARD = os.environ.get("NUC_GUARD", "/guardstate/state.json")
WD = os.environ.get("NUC_WD", "/wdstate/state.json")
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
PORT = int(os.environ.get("PORT", "8099"))
ALLOWED_HOSTS = set(os.environ.get("ALLOWED_HOSTS", "nuc.lab,test-nuc.lab,127.0.0.1:8099,localhost:8099").split(","))
nucconf.CONFIG = DATA + "/config.json"
CMDS = {"wake", "sleep", "wake_all", "test_notify"}
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml"}


def jread(path, default=None, cap=200000):
    v = nucconf.read_json_safe(path, cap)
    return default if v is None else v


def registry():
    out = {}
    for k, a in (jread(REG, {}).get("apps") or {}).items():
        out[k] = {"title": a.get("title", k), "default_idle_min": a.get("default_idle_min", 30)}
    return out


def num(path):
    try:
        return float(open(path).read().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def psi(name):
    try:
        for line in open(f"/proc/pressure/{name}"):
            p = line.split()
            if p[0] == "some":
                return float(dict(x.split("=") for x in p[1:])["avg60"])
    except (OSError, ValueError, KeyError):
        pass
    return None


def temp():
    best = None
    for i in range(12):
        z = f"/sys/class/thermal/thermal_zone{i}"
        try:
            t = int(open(z + "/temp").read()) / 1000
            if open(z + "/type").read().strip() == "x86_pkg_temp":
                return t
            best = max(best or 0, t)
        except OSError:
            pass
    return best


def disk(path):
    try:
        u = shutil.disk_usage(path)
        return {"pct": round(u.used * 100 / u.total), "free_gb": u.free // 2**30, "total_gb": u.total // 2**30}
    except OSError:
        return None


def meminfo():
    m = {}
    try:
        for line in open("/proc/meminfo"):
            k, v = line.split(":")
            m[k] = int(v.split()[0]) // 1024
    except OSError:
        pass
    return {"total": m.get("MemTotal"), "available": m.get("MemAvailable"), "swap_used": (m.get("SwapTotal", 0) - m.get("SwapFree", 0))}


def overview():
    g, w = jread(GUARD, {}), jread(WD, {})
    return {"time": int(time.time()), "temp": temp(), "load": [float(x) for x in open("/proc/loadavg").read().split()[:3]],
            "cpu_psi": psi("cpu"), "io_psi": psi("io"), "mem": meminfo(), "uptime": num("/proc/uptime"),
            "disk_root": disk(DATA), "disk_data": disk("/host-data"),
            "guard": {"level": g.get("level"), "held": sorted((g.get("touched") or {}).keys())},
            "watchdog": {"failing": sorted((w.get("since") or {}).keys()), "alerts_open": sorted((w.get("alerted") or {}).keys())},
            "idle": jread(STATE + "/state.json", {}), "config": nucconf.load_config(), "apps": registry()}


def events():
    out = []
    try:
        with open(STATE + "/events.jsonl") as f:
            for line in f.readlines()[-80:]:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out[::-1]


def save_config(raw):
    cfg = nucconf.validate(raw)
    cfg["idle"]["apps"] = {k: v for k, v in cfg["idle"]["apps"].items() if k in registry()}
    path = DATA + "/config.json"
    if os.path.isfile(path):
        shutil.copyfile(path, path + ".prev")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    return cfg


def write_cmd(cmd, app):
    d = DATA + "/cmd"
    os.makedirs(d, exist_ok=True)
    name = f"{int(time.time() * 1000)}-{secrets.token_hex(3)}.json"
    with open(d + "/" + name + ".tmp", "w") as f:
        json.dump({"cmd": cmd, "app": app, "ts": time.time()}, f)
    os.replace(d + "/" + name + ".tmp", d + "/" + name)


class H(BaseHTTPRequestHandler):
    server_version = "nuc"

    def log_message(self, fmt, *a):
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    def send(self, code, body, ctype="application/json", extra=()):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def host_ok(self):
        return self.headers.get("Host", "") in ALLOWED_HOSTS

    def do_GET(self):
        if self.path == "/health":
            return self.send(200, b"ok", "text/plain")
        if not self.host_ok():
            return self.send(421, {"error": "bad host"})
        p = self.path.split("?")[0]
        if p == "/api/overview":
            return self.send(200, overview())
        if p == "/api/events":
            return self.send(200, events())
        if p in ("/", "/index.html"):
            p = "/index.html"
        f = os.path.normpath(os.path.join(STATIC, p.lstrip("/")))
        if not f.startswith(STATIC + os.sep) or not os.path.isfile(f):
            return self.send(404, {"error": "not found"})
        self.send(200, open(f, "rb").read(), MIME.get(os.path.splitext(f)[1], "application/octet-stream"))

    def do_POST(self):
        if not self.host_ok():
            return self.send(421, {"error": "bad host"})
        origin = self.headers.get("Origin", "")
        if self.headers.get("X-NUC") != "1" or origin.split("://", 1)[-1] != self.headers.get("Host", "-"):
            return self.send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 8192:
                raise ValueError
            body = json.loads(self.rfile.read(n))
        except ValueError:
            return self.send(400, {"error": "bad body"})
        p = self.path.split("?")[0]
        if p == "/api/config":
            return self.send(200, save_config(body))
        if p == "/api/cmd":
            cmd, app = body.get("cmd") if isinstance(body, dict) else None, body.get("app") if isinstance(body, dict) else None
            if cmd not in CMDS or (cmd in ("wake", "sleep") and app not in registry()):
                return self.send(400, {"error": "unknown command or app"})
            write_cmd(cmd, app if cmd in ("wake", "sleep") else None)
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
