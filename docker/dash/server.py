#!/usr/bin/env python3
"""homelab dashboard backend (stdlib only). Serves static/ and a small JSON API.
Runs on host network at 127.0.0.1:8097; nginx dash.lab + Authentik forward auth in front."""
import json, os, re, sqlite3, threading, time, urllib.request, urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
DATA = Path(os.environ.get("DATA_DIR", "/data"))
CS2_DB = os.environ.get("CS2_DB", "/cs2/cs2dash.db")
KUMA = "http://127.0.0.1:3001/api/status-page"
GLANCES = "http://127.0.0.1:61208/api/4"
DESKTOP = "http://127.0.0.1:8091"
DOCKER = os.environ.get("DOCKER_URL", "http://127.0.0.1:2376")      # control proxy: start/stop/restart only
DOCKER_RO = os.environ.get("DOCKER_RO_URL", "http://127.0.0.1:2377")  # read-only proxy
CS2_STATE = "http://127.0.0.1:3011/state"
DROP_URL = os.environ.get("DROP_URL", "http://127.0.0.1:8098")       # drop.lab backend; DROP_TOKEN = the "dash" token in its DROP_TOKENS
DROP_TOKEN = os.environ.get("DROP_TOKEN", "")
SLUG = "homelab"
SET_LOCK = threading.Lock()                                           # settings.json is read-modify-written by several routes
MAX_BODY = 1_000_000
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".png": "image/png",
         ".svg": "image/svg+xml", ".json": "application/json", ".webmanifest": "application/manifest+json",
         ".woff2": "font/woff2", ".jpg": "image/jpeg", ".webp": "image/webp"}
WALL_MAX = 900_000                                                     # wallpaper upload (the browser shrinks it first)
PROM = "http://127.0.0.1:9090/api/v1"
PIHOLE = "http://127.0.0.1:8081/api"
PIHOLE_KEY = os.environ.get("PIHOLE_KEY", "")                          # Pi-hole v6 app password (Network page); optional
SPEEDTEST = "http://127.0.0.1:8088/api/speedtest/latest"
SCRUTINY = "http://127.0.0.1:8086/api/summary"


def fetch(url, timeout=3, method="GET", headers=None, body=None):
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(url, method=method, data=data, headers=dict(headers or {}, **({"Content-Type": "application/json"} if body is not None else {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return {"raw": raw.decode("utf8", "replace")}


def safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


_cache = {}
def cached(key, ttl, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


def cfg():
    return json.loads((ROOT / "config.json").read_text())


def read_settings():
    # a missing file is empty settings; an unreadable one raises, so a save never wipes it
    f = DATA / "settings.json"
    if not f.exists(): return {}
    v = json.loads(f.read_text())
    if not isinstance(v, dict): raise ValueError("settings.json is not an object")
    return v


def read_settings_safe():
    try: return read_settings()
    except Exception: return {}


def write_settings(obj):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / "settings.tmp"
    tmp.write_text(json.dumps(obj, indent=1))
    tmp.replace(DATA / "settings.json")


UI_WIDGETS = ["apps", "services", "nuc", "desktop", "backups", "speed", "notes", "drop", "cs2", "links"]
UI_OFF = ["backups", "speed", "notes"]                                 # new widgets start switched off
UI_THEMES = ("bauhaus", "dark", "light", "paper", "auto")
UI_PROF = {"layout": "focus", "widgets": {"order": list(UI_WIDGETS), "hidden": list(UI_OFF)}, "sizes": {}}
UI_DEFAULT = {"accent": "", "theme": "bauhaus", "font": "geist", "density": "cozy", "refresh": "normal", "wallpaper": False, "split": False,
              **json.loads(json.dumps(UI_PROF)), "phone": None, "pinned": [], "hiddenApps": []}


def clean_prof(u):
    o = json.loads(json.dumps(UI_PROF))
    if not isinstance(u, dict):
        return o
    if u.get("layout") in ("focus", "grid"):
        o["layout"] = u["layout"]
    w = u.get("widgets")
    if isinstance(w, dict) and isinstance(w.get("order"), list):
        order = []
        for x in w["order"]:
            if x in UI_WIDGETS and x not in order:
                order.append(x)
        o["widgets"]["order"] = order + [x for x in UI_WIDGETS if x not in order]
        hid = [x for x in w.get("hidden", []) if x in UI_WIDGETS] if isinstance(w.get("hidden"), list) else []
        known = set(w["order"])
        o["widgets"]["hidden"] = hid + [x for x in UI_OFF if x not in known and x not in hid]
    sz = u.get("sizes")
    if isinstance(sz, dict):
        o["sizes"] = {k: v for k, v in sz.items() if k in UI_WIDGETS and v in ("s", "m", "l")}
    return o


def clean_ui(u):
    """Validate the page settings from the browser (same rules as clean() in static/shell.js)."""
    o = json.loads(json.dumps(UI_DEFAULT))
    if not isinstance(u, dict):
        return o
    if isinstance(u.get("accent"), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", u["accent"]) and u["accent"].lower() != "#9db8f5":
        o["accent"] = u["accent"].lower()
    if u.get("theme") in UI_THEMES:
        o["theme"] = u["theme"]
    if u.get("font") in ("geist", "system"):
        o["font"] = u["font"]
    if u.get("density") in ("cozy", "compact"):
        o["density"] = u["density"]
    if u.get("refresh") in ("normal", "slow"):
        o["refresh"] = u["refresh"]
    o["wallpaper"] = u.get("wallpaper") is True
    o["split"] = u.get("split") is True
    o.update(clean_prof(u))
    o["phone"] = clean_prof(u["phone"]) if isinstance(u.get("phone"), dict) else None
    for k, cap in (("pinned", 60), ("hiddenApps", 100)):
        v = u.get(k)
        o[k] = [str(x)[:60 if k == "pinned" else 100] for x in v if isinstance(x, str)][:cap] if isinstance(v, list) else []
    return o


def read_ui():
    return clean_ui(read_settings_safe().get("ui"))


def containers():
    def go():
        return {c["Names"][0].lstrip("/"): c for c in fetch(f"{DOCKER_RO}/containers/json?all=1", timeout=4)}
    return safe(lambda: cached("dock", 3, go)) or {}


def kuma_groups():
    def go():
        page = fetch(f"{KUMA}/{SLUG}")
        hb = fetch(f"{KUMA}/heartbeat/{SLUG}")
        beats, upt = hb.get("heartbeatList", {}), hb.get("uptimeList", {})
        groups = []
        for g in page.get("publicGroupList", []):
            mons = []
            for m in g.get("monitorList", []):
                last = (beats.get(str(m["id"])) or [{}])[-1]
                mons.append({"name": m["name"], "group": g["name"], "status": last.get("status"),
                             "ping": last.get("ping"), "uptime": upt.get(f"{m['id']}_24"), "msg": last.get("msg"),
                             "beats": [b.get("status") for b in (beats.get(str(m["id"])) or [])[-40:]]})
            groups.append({"name": g["name"], "monitors": mons})
        return groups
    return safe(lambda: cached("kuma", 8, go))


def docker_up(c):
    """Docker's own verdict for one container: 1 = running and not unhealthy, 0 = not, None = unknown."""
    if not c:
        return None
    st = str(c.get("Status", ""))
    return 1 if c.get("State") == "running" and "unhealthy" not in st else 0


def monitor_rows():
    """Kuma monitors with status taken from Docker for container-backed ones (Kuma's own Docker check
    broke the whole board when the socket proxy restarted). Kuma stays the source for HTTP checks,
    history bars and uptime %; falls back to Kuma if Docker gives no answer for that container."""
    groups = kuma_groups()
    if groups is None:
        return None
    smap = cfg()["services"]
    dock = containers()
    out = []
    for g in groups:
        mons = []
        for m in g["monitors"]:
            m = dict(m)   # kuma_groups() is cached: never mutate it
            cn = smap.get(m["name"], {}).get("container")
            d = docker_up(dock.get(cn)) if (cn and dock) else None
            m["kuma_status"] = m["status"]
            if d is not None:
                m["status"] = d
                m["source"] = "docker"
            mons.append(m)
        out.append(dict(g, monitors=mons))
    return out


def services(show_hidden=False):
    """Kuma monitors + Docker state + dash overrides -> categories with rows."""
    groups = monitor_rows()
    if groups is None:
        return None
    conf = cfg()
    smap, prot = conf["services"], set(conf["protected"])
    ov = read_settings_safe().get("services", {})
    dock = containers()
    cats = {}
    order = []
    for g in groups:
        for m in g["monitors"]:
            info = smap.get(m["name"], {})
            cn = info.get("container")
            o = ov.get(m["name"], {})
            if o.get("hidden") and not show_hidden:
                continue
            cat = o.get("category") or g["name"]
            row = dict(m, key=m["name"], display=o.get("name") or m["name"], icon=info.get("icon"),
                       url=info.get("url"), container=cn, protected=cn in prot,
                       state=(dock.get(cn) or {}).get("State") if cn else None, category=cat,
                       hidden=bool(o.get("hidden")))
            if cat not in cats:
                cats[cat] = []; order.append(cat)
            cats[cat].append(row)
    return [{"name": n, "monitors": cats[n]} for n in order]


def service_detail(key):
    conf = cfg()
    info = conf["services"].get(key)
    if info is None:
        return None
    cn = info.get("container")
    d = {"key": key, "container": cn, "url": info.get("url"), "protected": cn in conf["protected"],
         "note": conf["service_notes"].get(cn), "settings": read_settings_safe().get("services", {}).get(key, {})}
    if cn:
        ins = safe(lambda: fetch(f"{DOCKER_RO}/containers/{cn}/json", timeout=4))
        if ins:
            st = ins.get("State", {})
            d["docker"] = {"image": ins.get("Config", {}).get("Image"), "state": st.get("Status"),
                           "started": st.get("StartedAt"), "health": (st.get("Health") or {}).get("Status"),
                           "restarts": ins.get("RestartCount"),
                           "policy": ins.get("HostConfig", {}).get("RestartPolicy", {}).get("Name"),
                           "exit": st.get("ExitCode")}
    return d


def power(key, action):
    conf = cfg()
    cn = conf["services"].get(key, {}).get("container")
    if not cn:
        return 400, "No container for this item."
    if cn in conf["protected"]:
        return 403, "This one is locked."
    path = {"on": "start", "off": "stop?t=15", "restart": "restart?t=15"}.get(action)
    if not path:
        return 400, "Unknown action."
    try:
        req = urllib.request.Request(f"{DOCKER}/containers/{cn}/{path}", method="POST", data=b"")
        urllib.request.urlopen(req, timeout=40).read()
    except urllib.error.HTTPError as e:
        if e.code != 304:
            return 502, f"Docker said {e.code}"
    except Exception as e:
        return 502, f"error: {e}"
    _cache.pop("dock", None)
    return 200, {"on": "Started", "off": "Stopped", "restart": "Restarted"}[action]


def drop_call(method, path, payload=None):
    """Talk to the drop backend with the dash token. None = not configured."""
    if not DROP_TOKEN:
        return None
    data = json.dumps(payload).encode() if payload is not None else None
    h = {"Authorization": "Bearer " + DROP_TOKEN, "X-Drop": "1"}
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(DROP_URL + path, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"{}")


def drop_recent():
    if not DROP_TOKEN:
        return {"configured": False}

    def go():
        items = drop_call("GET", "/api/items?since=-1").get("items", [])
        keep = ("id", "kind", "name", "size", "mime", "device", "created", "pinned")
        out = []
        for it in items[:5]:
            row = {k: it.get(k) for k in keep}
            if it.get("kind") != "file":
                t = str(it.get("text", ""))
                row["text"] = t[:2000] if it.get("kind") == "link" else t[:200]
            out.append(row)
        return {"configured": True, "count": len(items), "items": out}
    try:
        return cached("drop", 3, go)
    except Exception:
        return {"configured": True, "error": "unreachable"}


def summary():
    """One cheap call for the status strip and the top-bar dot."""
    out = {"services": None, "containers": None, "desktop": cached("desk", 10, desktop)}
    groups = monitor_rows()
    if groups is not None:
        mons = [m for g in groups for m in g["monitors"]]
        out["services"] = {"up": sum(1 for m in mons if m["status"] == 1), "total": len(mons),
                           "down": [m["name"] for m in mons if m["status"] == 0]}
    dock = containers()
    if dock:
        out["containers"] = {"running": sum(1 for c in dock.values() if c.get("State") == "running"), "total": len(dock),
                             "unhealthy": [n for n, c in dock.items() if "unhealthy" in str(c.get("Status", ""))
                                           or c.get("State") == "restarting"]}
    return out


def nuc():
    def go():
        g = lambda p: safe(lambda: fetch(f"{GLANCES}/{p}"))
        cpu, mem, up = g("quicklook"), g("mem"), g("uptime")
        fs = g("fs") or []
        root = next((f for f in fs if f.get("mnt_point") == "/rootfs"), None)
        temps = g("sensors") or []
        pkg = next((s for s in temps if "Package" in s.get("label", "")), None)
        net = [n for n in (g("network") or []) if n.get("interface_name") not in ("lo",)
               and not n.get("interface_name", "").startswith(("veth", "br-", "docker"))]
        rx = sum(n.get("bytes_recv_rate_per_sec") or 0 for n in net)
        tx = sum(n.get("bytes_sent_rate_per_sec") or 0 for n in net)
        load = g("load") or {}
        return {"cpu": cpu and cpu.get("cpu"), "mem": mem and mem.get("percent"),
                "mem_used": mem and mem.get("used"), "mem_total": mem and mem.get("total"),
                "temp": pkg and pkg.get("value"), "disk": root and root.get("percent"),
                "disk_used": root and root.get("used"), "disk_total": root and root.get("size"),
                "rx": rx, "tx": tx, "uptime": up if isinstance(up, str) else None,
                "load": load.get("min5")}
    return safe(lambda: cached("nuc", 2, go))


# ---- monitoring / storage / network pages ------------------------------------------------------
def prom_range(expr, hours, points=96):
    end = int(time.time()); step = max(30, hours * 3600 // points)
    from urllib.parse import urlencode
    d = fetch(f"{PROM}/query_range?" + urlencode({"query": expr, "start": end - hours * 3600, "end": end, "step": step}), timeout=6)
    res = d["data"]["result"]
    if not res:
        return []
    return [round(float(v), 2) if v not in ("NaN", "+Inf", "-Inf") else None for _, v in res[0]["values"]]


def prom_vec(expr):
    from urllib.parse import urlencode
    return fetch(f"{PROM}/query?" + urlencode({"query": expr}), timeout=5)["data"]["result"]


HIST = {"cpu": '100-avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))*100',
        "mem": '(1-node_memory_MemAvailable_bytes/node_memory_MemTotal_bytes)*100',
        "rx": 'sum(rate(node_network_receive_bytes_total{device!~"lo|veth.*|br-.*|docker.*"}[5m]))',
        "tx": 'sum(rate(node_network_transmit_bytes_total{device!~"lo|veth.*|br-.*|docker.*"}[5m]))',
        "temp": 'max(node_hwmon_temp_celsius{chip="platform_coretemp_0"})',
        "load": 'node_load5'}


def history(hours):
    hours = hours if hours in (1, 6, 24, 168) else 24
    def go():
        out = {k: safe(lambda e=e: prom_range(e, hours), []) for k, e in HIST.items()}
        out["hours"] = hours
        return out
    return cached(f"hist{hours}", 60, go)


def _one_stats(name):
    """One container's CPU (percent of one core) and working-set memory, straight from Docker."""
    d = fetch(f"{DOCKER_RO}/containers/{name}/stats?stream=false", timeout=8)
    cpu, pre = d.get("cpu_stats", {}), d.get("precpu_stats", {})
    dc = cpu.get("cpu_usage", {}).get("total_usage", 0) - pre.get("cpu_usage", {}).get("total_usage", 0)
    ds = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
    ncpu = cpu.get("online_cpus") or len(cpu.get("cpu_usage", {}).get("percpu_usage") or []) or 1
    pct = round(dc / ds * ncpu * 100, 1) if ds > 0 and dc >= 0 else 0.0
    m = d.get("memory_stats", {})
    st = m.get("stats", {})
    mem = max(0, (m.get("usage") or 0) - (st.get("inactive_file") or st.get("total_inactive_file") or 0))
    return {"name": name, "cpu": pct, "mem": mem}


def top_containers():
    """Top 8 by CPU and by memory, read from Docker (no cAdvisor/Prometheus needed)."""
    def go():
        from concurrent.futures import ThreadPoolExecutor
        names = [n for n, c in containers().items() if c.get("State") == "running"]
        with ThreadPoolExecutor(max_workers=12) as ex:
            rows = [r for r in ex.map(lambda n: safe(lambda: _one_stats(n)), names) if r]
        return {"cpu": [{"name": r["name"], "v": r["cpu"]} for r in sorted(rows, key=lambda r: -r["cpu"])[:8]],
                "mem": [{"name": r["name"], "v": r["mem"]} for r in sorted(rows, key=lambda r: -r["mem"])[:8]]}
    # stale-while-revalidate: the page never waits ~5 s for 40 one-second samples
    hit = _cache.get("topc")
    now = time.time()
    if hit and now - hit[0] < 30:
        return hit[1]
    def refresh():
        try:
            _cache["topc"] = (time.time(), go())
        finally:
            _top_busy.clear()
    if not _top_busy.is_set():
        _top_busy.set()
        threading.Thread(target=refresh, daemon=True).start()
    if hit:
        return hit[1]
    for _ in range(120):   # first ever call: wait up to 12 s
        time.sleep(0.1)
        h = _cache.get("topc")
        if h:
            return h[1]
    return None


_top_busy = threading.Event()


def status_json():
    """Written by the host (host/dash-status): backup + Tailscale. Missing = the host job has not run yet."""
    try:
        d = json.loads((DATA / "status.json").read_text())
        d["age"] = int(time.time() - d.get("t", 0))
        return d
    except Exception:
        return None


def storage():
    def go():
        fs = []
        for r in prom_vec('node_filesystem_size_bytes{fstype!~"tmpfs|overlay|squashfs|ramfs"}'):
            mp = r["metric"]["mountpoint"]
            if mp.startswith(("/var/lib/docker", "/run", "/sys", "/proc")) or any(f["mount"] == mp for f in fs):
                continue
            free = prom_vec(f'node_filesystem_avail_bytes{{mountpoint="{mp}"}}')
            size = float(r["value"][1]); fr = float(free[0]["value"][1]) if free else 0
            fs.append({"mount": mp, "size": size, "free": fr, "dev": r["metric"].get("device")})
        smart = []
        sc = safe(lambda: fetch(SCRUTINY, timeout=4))
        for k, v in ((sc or {}).get("data", {}).get("summary") or {}).items():
            dv, sm = v.get("device", {}), v.get("smart", {})
            smart.append({"name": dv.get("model_name") or k, "ok": dv.get("device_status") == 0, "temp": sm.get("temp"),
                          "hours": sm.get("power_on_hours"), "cap": dv.get("capacity")})
        return {"fs": fs, "smart": smart}
    d = safe(lambda: cached("storage", 30, go)) or {"fs": [], "smart": []}
    st = status_json()
    d["backup"] = st.get("backup") if st else None
    d["status_age"] = st.get("age") if st else None
    return d


def speedtest():
    def go():
        d = fetch(SPEEDTEST, timeout=5).get("data") or {}
        return {"down": d.get("download"), "up": d.get("upload"), "ping": d.get("ping"), "server": d.get("server_name"),
                "at": d.get("created_at"), "failed": d.get("failed")}
    return safe(lambda: cached("speed", 300, go))


_pihole = {"sid": None, "t": 0}
def pihole():
    if not PIHOLE_KEY:
        return None
    def go():
        if not _pihole["sid"] or time.time() - _pihole["t"] > 240:
            a = fetch(f"{PIHOLE}/auth", method="POST", body={"password": PIHOLE_KEY}, timeout=4)
            _pihole["sid"], _pihole["t"] = a["session"]["sid"], time.time()
        q = fetch(f"{PIHOLE}/stats/summary", headers={"X-FTL-SID": _pihole["sid"]}, timeout=4)
        return {"total": q["queries"]["total"], "blocked": q["queries"]["blocked"], "pct": q["queries"]["percent_blocked"],
                "domains": q.get("gravity", {}).get("domains_being_blocked"), "clients": q.get("clients", {}).get("active")}
    try:
        return cached("pihole", 20, go)
    except Exception:
        _pihole["sid"] = None
        return None


def network():
    st = status_json()
    return {"pihole": pihole(), "speed": speedtest(), "tailscale": st.get("tailscale") if st else None,
            "status_age": st.get("age") if st else None}


# sticky notes live in the dash's own data folder
NOTES_LOCK = threading.Lock()
def read_notes():
    try:
        v = json.loads((DATA / "notes.json").read_text())
        return v if isinstance(v, list) else []
    except Exception:
        return []


def write_notes(items):
    tmp = DATA / "notes.json.tmp"
    tmp.write_text(json.dumps(items, ensure_ascii=False))
    tmp.replace(DATA / "notes.json")


def clean_notes(v):
    out = []
    for n in (v if isinstance(v, list) else [])[:40]:
        if isinstance(n, dict) and isinstance(n.get("text"), str):
            out.append({"id": str(n.get("id", ""))[:20] or str(int(time.time() * 1000)), "text": n["text"][:600],
                        "c": n.get("c") if n.get("c") in (0, 1, 2, 3) else 0})
    return out



def desktop():
    st = safe(lambda: fetch(f"{DESKTOP}/status", timeout=4))
    return {"up": None if st is None else bool(st.get("up"))}


def cs2_db():
    db = sqlite3.connect(f"file:{CS2_DB}?mode=ro", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    return db


MATCH_SQL = (
    "SELECT m.id,m.map,m.mode,m.source,m.started_at,m.ended_at,m.score_us,m.score_them,m.result,"
    "COALESCE(p.kills,r.k) kills,COALESCE(p.deaths,r.d) deaths,p.assists,p.adr,"
    "COALESCE(p.hs_pct,CASE WHEN r.k>0 THEN 100.0*r.h/r.k END) hs_pct,p.rating,p.kast,r.n rounds "
    "FROM matches m LEFT JOIN player_stats p ON p.match_id=m.id AND p.steamid=? "
    "LEFT JOIN (SELECT match_id,COUNT(*) n,SUM(kills) k,SUM(headshots) h,SUM(died) d FROM rounds GROUP BY match_id) r ON r.match_id=m.id "
    "WHERE m.result IS NOT NULL ORDER BY m.started_at DESC LIMIT 500")


def totals(rows):
    n = len(rows)
    k = sum(r["kills"] or 0 for r in rows); d = sum(r["deaths"] or 0 for r in rows)
    avg = lambda key, nd=None: (lambda v: round(sum(v) / len(v), nd) if v else None)([r[key] for r in rows if r[key]])
    hs = [r["hs_pct"] for r in rows if r["hs_pct"] is not None]
    return {"matches": n, "wins": sum(1 for r in rows if r["result"] == "win"),
            "losses": sum(1 for r in rows if r["result"] == "loss"),
            "kills": k, "deaths": d, "kd": round(k / d, 2) if d else None,
            "rating": avg("rating", 2), "adr": (lambda v: round(v) if v else None)(avg("adr")),
            "hs": round(sum(hs) / len(hs)) if hs else None}


def cs2():
    """Short version for the home card."""
    live = safe(lambda: fetch(CS2_STATE, timeout=2))
    out = {"live": live, "recent": [], "totals": None}
    def q():
        rows = [dict(r) for r in cs2_db().execute(MATCH_SQL, (os.environ.get("CS2DASH_STEAMID", ""),)).fetchall()]
        out["recent"] = rows[:3]
        out["totals"] = totals(rows)
    safe(q)
    return out


def cs2_stats():
    live = safe(lambda: fetch(CS2_STATE, timeout=2))
    out = {"live": live, "matches": [], "totals": None, "maps": [], "sides": {}, "streak": None}
    def q():
        db = cs2_db()
        rows = [dict(r) for r in db.execute(MATCH_SQL, (os.environ.get("CS2DASH_STEAMID", ""),)).fetchall()]
        out["matches"] = rows[:60]
        out["totals"] = totals(rows)
        maps = {}
        for r in rows:
            maps.setdefault(r["map"], []).append(r)
        out["maps"] = sorted(({"map": m, **totals(v)} for m, v in maps.items()), key=lambda x: -x["matches"])
        sides = {}
        for t, won, n, kills, hs, died, eq in db.execute(
                "SELECT my_team, winner=my_team, COUNT(*), SUM(kills), SUM(headshots), SUM(died), AVG(equip_value) "
                "FROM rounds WHERE my_team IS NOT NULL GROUP BY my_team, winner=my_team").fetchall():
            x = sides.setdefault(t, {"rounds": 0, "won": 0, "kills": 0, "deaths": 0})
            x["rounds"] += n; x["kills"] += kills or 0; x["deaths"] += died or 0
            if won: x["won"] += n
        out["sides"] = sides
        rr = db.execute("SELECT COUNT(*),SUM(kills),SUM(headshots),SUM(died),AVG(equip_value),"
                        "SUM(bomb='planted' OR bomb='exploded'),SUM(bomb='defused') FROM rounds").fetchone()
        out["rounds"] = {"n": rr[0], "kills": rr[1], "hs": rr[2], "deaths": rr[3], "equip": rr[4] and round(rr[4]),
                         "plants": rr[5], "defuses": rr[6]}
        st, kind = 0, None
        for r in rows:
            if kind is None: kind = r["result"]
            if r["result"] == kind: st += 1
            else: break
        out["streak"] = {"kind": kind, "n": st} if kind else None
    safe(q)
    return out


def cs2_match(mid):
    def q():
        db = cs2_db()
        rounds = [dict(r) for r in db.execute(
            "SELECT round_no,my_team,winner,bomb,kills,headshots,died,money_start,equip_value FROM rounds "
            "WHERE match_id=? ORDER BY round_no", (mid,)).fetchall()]
        return {"rounds": rounds}
    return safe(q) or {"rounds": []}


def links_file():
    return DATA / "links.json"


def read_links():
    f = links_file()
    if f.exists():
        return safe(lambda: json.loads(f.read_text()), [])
    return json.loads((ROOT / "config.json").read_text()).get("links", [])


class H(BaseHTTPRequestHandler):
    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/config":
            cfg = json.loads((ROOT / "config.json").read_text())
            cfg["links"] = read_links()
            return self.send_json(cfg)
        if p == "/api/summary": return self.send_json(summary())
        if p == "/api/drop": return self.send_json(drop_recent())
        if p == "/api/settings/ui": return self.send_json(read_ui())
        if p == "/api/services": return self.send_json(services())
        if p == "/api/services/all": return self.send_json(services(True))
        if p == "/api/nuc": return self.send_json(nuc())
        if p == "/api/desktop": return self.send_json(desktop())
        if p == "/api/cs2": return self.send_json(cs2())
        if p == "/api/cs2/stats": return self.send_json(cs2_stats())
        if p == "/api/cs2/match":
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            try: mid = int(q.get("id", ["0"])[0])
            except ValueError: mid = 0
            return self.send_json(cs2_match(mid))
        if p == "/api/service":
            from urllib.parse import urlparse, parse_qs
            d = service_detail(parse_qs(urlparse(self.path).query).get("name", [""])[0])
            return self.send_json(d or {"error": "unknown"}, 200 if d else 404)
        if p == "/api/history":
            from urllib.parse import urlparse, parse_qs
            try: h = int(parse_qs(urlparse(self.path).query).get("h", ["24"])[0])
            except ValueError: h = 24
            return self.send_json(history(h))
        if p == "/api/containers/top": return self.send_json(top_containers())
        if p == "/api/storage": return self.send_json(storage())
        if p == "/api/network": return self.send_json(network())
        if p == "/api/speedtest": return self.send_json(speedtest())
        if p == "/api/notes": return self.send_json(read_notes())
        if p == "/api/backup": return self.send_json((status_json() or {}).get("backup"))
        if p == "/wallpaper.jpg":
            try: b = (DATA / "wallpaper.jpg").read_bytes()
            except OSError: return self.send_json({"error": "none"}, 404)
            self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); return self.wfile.write(b)
        if p == "/health": return self.send_json({"ok": True})
        if p in ("/monitoring", "/storage", "/network", "/cs2", "/desktop"):      # old pages are sections of the one page now
            self.send_response(302); self.send_header("Location", "/#" + p[1:]); self.send_header("Content-Length", "0"); self.end_headers(); return
        if p == "/settings": p = "/settings.html"
        if p == "/admin": p = "/admin.html"
        f = (STATIC / ("index.html" if p == "/" else p.lstrip("/"))).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            return self.send_json({"error": "not found"}, 404)
        b = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(f.suffix, "application/octet-stream"))
        # icons/fonts/maps never change in place: cache them hard so tiles paint at once (no auth round trip per icon)
        long = p.startswith(("/icons/", "/fonts/", "/maps/"))
        self.send_header("Cache-Control", "private, max-age=2592000" if long else "no-cache")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        if self.headers.get("X-Dash") != "1":
            return self.send_json({"error": "forbidden"}, 403)
        p = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length") or 0)
        if n > (WALL_MAX if p == "/api/wallpaper" else MAX_BODY):
            return self.send_json({"error": "too large"}, 413)
        body = self.rfile.read(n) if n else b""
        if p in ("/api/desktop/wake", "/api/desktop/off"):
            act = "wake" if p.endswith("wake") else "off"
            try:
                r = fetch(f"{DESKTOP}/{act}", timeout=25, method="POST")
                _cache.pop("desk", None)
                return self.send_json({"message": r.get("message", "ok")})
            except Exception as e:
                return self.send_json({"message": f"error: {e}"}, 502)
        if p in ("/api/service/power", "/api/service/settings"):
            try:
                req = json.loads(body)
                key = req["name"]
                assert key in cfg()["services"]
            except Exception:
                return self.send_json({"error": "bad request"}, 400)
            if p.endswith("power"):
                code, msg = power(key, req.get("action"))
                return self.send_json({"message": msg}, code)
            o = {}
            if str(req.get("display", "")).strip(): o["name"] = str(req["display"]).strip()[:40]
            if str(req.get("category", "")).strip(): o["category"] = str(req["category"]).strip()[:30]
            if req.get("hidden"): o["hidden"] = True
            with SET_LOCK:
                try: st = read_settings()
                except Exception: return self.send_json({"error": "settings.json is unreadable; fix or delete it on the server"}, 500)
                if o: st.setdefault("services", {})[key] = o
                else: st.get("services", {}).pop(key, None)
                write_settings(st)
            _cache.pop("kuma", None)
            return self.send_json({"ok": True})
        if p == "/api/wallpaper":
            if body[:3] != b"\xff\xd8\xff":
                return self.send_json({"error": "not a JPEG"}, 400)
            (DATA / "wallpaper.jpg").write_bytes(body)
            return self.send_json({"ok": True})
        if p == "/api/wallpaper/clear":
            try: (DATA / "wallpaper.jpg").unlink()
            except OSError: pass
            return self.send_json({"ok": True})
        if p == "/api/notes":
            try: items = clean_notes(json.loads(body))
            except ValueError: return self.send_json({"error": "bad notes"}, 400)
            with NOTES_LOCK: write_notes(items)
            return self.send_json({"ok": True})
        if p == "/api/settings/ui":
            try:
                ui = clean_ui(json.loads(body))
            except ValueError:
                return self.send_json({"error": "bad settings"}, 400)
            with SET_LOCK:
                try: st = read_settings()
                except Exception: return self.send_json({"error": "settings.json is unreadable; fix or delete it on the server"}, 500)
                st["ui"] = ui
                write_settings(st)
            return self.send_json({"ok": True})
        if p == "/api/drop/text":
            try:
                text = str(json.loads(body)["text"]).strip()
                assert 0 < len(text) <= 20000
            except Exception:
                return self.send_json({"error": "bad text"}, 400)
            if not DROP_TOKEN:
                return self.send_json({"error": "drop is not set up"}, 503)
            try:
                drop_call("POST", "/api/text", {"text": text})
            except urllib.error.HTTPError as e:
                return self.send_json({"error": f"drop said {e.code} (check DROP_TOKEN)"}, 502)
            except Exception:
                return self.send_json({"error": "drop unreachable"}, 502)
            _cache.pop("drop", None)
            return self.send_json({"ok": True})
        if p == "/api/links":
            try:
                links = json.loads(body)
                assert isinstance(links, list) and len(links) < 200
                links = [{"name": str(l["name"])[:60], "url": str(l["url"])[:500]} for l in links
                         if str(l["url"]).startswith(("http://", "https://"))]
            except Exception:
                return self.send_json({"error": "bad links"}, 400)
            DATA.mkdir(parents=True, exist_ok=True)
            with SET_LOCK:
                tmp = links_file().with_suffix(".tmp")
                tmp.write_text(json.dumps(links, indent=1))
                tmp.replace(links_file())
            return self.send_json({"ok": True})
        self.send_json({"error": "not found"}, 404)

    def log_message(self, *a): pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8097"))), H).serve_forever()
