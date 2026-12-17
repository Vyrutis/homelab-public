"""nucconf: shared, defensive config + event log for the nuc-* root scripts.

The web page (nuc.lab, uid 1000) writes /srv/nuc/config.json. Root scripts read it ONLY through load_config():
- opened with O_NOFOLLOW, must be a small regular file, parsed as JSON only;
- every field is validated and clamped; anything wrong falls back to the built-in default for that field;
- a missing/corrupt file means all defaults, so a bad save can never disable the watchdog.
Events (what the scripts did) go to /var/lib/nuc-idle/events.jsonl (root-owned; the page mounts it read-only).
"""
import json, os, stat, time

CONFIG = "/srv/nuc/config.json"
OUT_DIR = "/var/lib/nuc-idle"
EVENTS = OUT_DIR + "/events.jsonl"
MAX_BYTES = 65536

DEFAULTS = {
    "idle": {"mode": "observe", "apps": {}},
    "guard": {"enabled": True, "temp": [80, 88, 95], "cpu": [40, 70], "mem": [2048, 1024, 512], "io": [20, 40], "throttle_cpus": 0.5},
    "watchdog": {"maintenance": False, "network": True, "network_reboot": True, "dns": True, "tailscale": True,
                 "containers": True, "disk": True, "backup": True, "units": True},
}


def read_json_safe(path, max_bytes=MAX_BYTES):
    """Read a small regular JSON file without following symlinks. Returns None on any problem."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
            return None
        data = os.read(fd, max_bytes + 1)
        if len(data) > max_bytes:
            return None
        return json.loads(data.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    finally:
        os.close(fd)


def _num_list(v, default, lo, hi, ascending=True, descending=False):
    """A list the same length as default, numbers in [lo, hi], strictly ordered; else the default."""
    if not isinstance(v, list) or len(v) != len(default):
        return list(default)
    try:
        out = [float(x) for x in v]
    except (TypeError, ValueError):
        return list(default)
    if any(not (lo <= x <= hi) for x in out):
        return list(default)
    ordered = all(a < b for a, b in zip(out, out[1:])) if ascending and not descending else \
              all(a > b for a, b in zip(out, out[1:])) if descending else True
    return out if ordered else list(default)


def _bool(v, default):
    return v if isinstance(v, bool) else default


def validate(raw):
    d = json.loads(json.dumps(DEFAULTS))  # deep copy
    if not isinstance(raw, dict):
        return d
    idle = raw.get("idle")
    if isinstance(idle, dict):
        if idle.get("mode") in ("off", "observe", "live"):
            d["idle"]["mode"] = idle["mode"]
        apps = idle.get("apps")
        if isinstance(apps, dict):
            for name, a in list(apps.items())[:50]:
                if isinstance(name, str) and len(name) <= 40 and isinstance(a, dict):
                    m = a.get("idle_min")
                    ok = isinstance(m, (int, float)) and not isinstance(m, bool) and 5 <= m <= 720
                    d["idle"]["apps"][name] = {"enabled": _bool(a.get("enabled"), False), "idle_min": int(m) if ok else 30}
    g = raw.get("guard")
    if isinstance(g, dict):
        dg = d["guard"]
        dg["enabled"] = _bool(g.get("enabled"), True)
        dg["temp"] = _num_list(g.get("temp"), dg["temp"], 60, 100)
        dg["cpu"] = _num_list(g.get("cpu"), dg["cpu"], 10, 100)
        dg["mem"] = _num_list(g.get("mem"), dg["mem"], 128, 16384, descending=True)
        dg["io"] = _num_list(g.get("io"), dg["io"], 5, 100)
        t = g.get("throttle_cpus")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and 0.1 <= t <= 4:
            dg["throttle_cpus"] = float(t)
    w = raw.get("watchdog")
    if isinstance(w, dict):
        for k in d["watchdog"]:
            d["watchdog"][k] = _bool(w.get(k), d["watchdog"][k])
    return d


def load_config(path=None):
    return validate(read_json_safe(path or CONFIG))


def event(source, msg, level="info"):
    """Append one line to the shared event log (root scripts only). Never raises."""
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        line = json.dumps({"t": int(time.time()), "src": source, "level": level, "msg": str(msg)[:300]})
        with open(EVENTS, "a") as f:
            f.write(line + "\n")
        if os.path.getsize(EVENTS) > 200_000:
            with open(EVENTS) as f:
                lines = f.readlines()[-500:]
            with open(EVENTS + ".tmp", "w") as f:
                f.writelines(lines)
            os.replace(EVENTS + ".tmp", EVENTS)
        os.chmod(EVENTS, 0o644)
    except OSError:
        pass
