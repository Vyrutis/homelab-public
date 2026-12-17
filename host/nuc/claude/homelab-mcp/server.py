#!/usr/bin/env python3
"""homelab-mcp: tiny read-only MCP server (stdio, stdlib only) for the NUC.
Tools: prom_query, prom_alerts, prom_down, docker_ps, docker_inspect, docker_logs, docker_stats.
Prometheus: GET only on 127.0.0.1:9090. Docker: GET only on the read-only socket proxy 127.0.0.1:2377
(dash-dockerproxy-ro, POST disabled). No tool can change anything."""
import json, sys, urllib.request, urllib.parse, re

PROM = "http://127.0.0.1:9090"
DOCKER = "http://127.0.0.1:2377"
NAME = re.compile(r"[A-Za-z0-9_.-]{1,64}")

def get(url, raw=False, timeout=15):
    with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as r:
        b = r.read()
    return b if raw else json.loads(b)

def clip(s, n=6000):
    return s if len(s) <= n else s[:n] + f"\n... [{len(s) - n} more chars cut]"

def prom_query(query):
    d = get(PROM + "/api/v1/query?" + urllib.parse.urlencode({"query": query}))
    if d.get("status") != "success":
        return json.dumps(d)
    out = []
    for r in d["data"]["result"][:50]:
        m = {k: v for k, v in r["metric"].items() if k != "__name__"}
        out.append(f'{r["metric"].get("__name__", "")}{json.dumps(m)} = {r["value"][1]}')
    return "\n".join(out) or "(no result)"

def prom_alerts():
    d = get(PROM + "/api/v1/alerts")["data"]["alerts"]
    return "\n".join(f'{a["state"]} {a["labels"].get("alertname")} {a["labels"].get("instance", "")} since {a.get("activeAt", "")}' for a in d) or "No alerts firing."

def prom_down():
    d = get(PROM + "/api/v1/targets")["data"]["activeTargets"]
    bad = [f'{t["labels"].get("job")} {t["scrapeUrl"]}: {t.get("lastError") or t["health"]}' for t in d if t["health"] != "up"]
    return "\n".join(bad) or f"All {len(d)} targets up."

def docker_ps(all=False):
    d = get(DOCKER + "/containers/json?all=" + ("1" if all else "0"))
    return "\n".join(f'{c["Names"][0].lstrip("/")}\t{c["State"]}\t{c["Status"]}\t{c["Image"].split("/")[-1]}' for c in sorted(d, key=lambda c: c["Names"][0])) or "(none)"

def _name(n):
    if not NAME.fullmatch(n or ""):
        raise ValueError("bad container name")
    return n

def docker_inspect(name):
    d = get(DOCKER + f"/containers/{_name(name)}/json")
    s = d["State"]
    return json.dumps({"image": d["Config"]["Image"], "state": s.get("Status"), "health": (s.get("Health") or {}).get("Status"),
                       "started": s.get("StartedAt"), "restarts": d.get("RestartCount"), "exit": s.get("ExitCode"),
                       "oom": s.get("OOMKilled"), "ports": list((d["NetworkSettings"].get("Ports") or {}).keys())}, indent=1)

def docker_logs(name, tail=40):
    tail = max(1, min(int(tail), 200))
    b = get(DOCKER + f"/containers/{_name(name)}/logs?stdout=1&stderr=1&timestamps=0&tail={tail}", raw=True, timeout=20)
    out, i = [], 0
    while i + 8 <= len(b):   # docker multiplexed stream: 8-byte header per frame (unless a TTY)
        if b[i] in (0, 1, 2) and b[i + 1:i + 4] == b"\0\0\0":
            n = int.from_bytes(b[i + 4:i + 8], "big"); out.append(b[i + 8:i + 8 + n]); i += 8 + n
        else:
            out = [b]; break
    return clip(b"".join(out).decode("utf-8", "replace"))

def docker_stats(name):
    d = get(DOCKER + f"/containers/{_name(name)}/stats?stream=false", timeout=20)
    cpu = d["cpu_stats"]; pre = d["precpu_stats"]
    dc = cpu["cpu_usage"]["total_usage"] - pre["cpu_usage"]["total_usage"]; ds = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
    pct = dc / ds * cpu.get("online_cpus", 1) * 100 if ds > 0 else 0
    mem = d["memory_stats"].get("usage", 0) - d["memory_stats"].get("stats", {}).get("inactive_file", 0)
    return f"cpu {pct:.1f}%  mem {mem / 1048576:.0f} MiB of {d['memory_stats'].get('limit', 0) / 1048576:.0f} MiB"

S = lambda **p: {"type": "object", "properties": p, "additionalProperties": False}
TOOLS = {
 "prom_query": (prom_query, "Run an instant PromQL query on the NUC Prometheus (read-only).", {**S(query={"type": "string"}), "required": ["query"]}),
 "prom_alerts": (prom_alerts, "List firing/pending Prometheus alerts.", S()),
 "prom_down": (prom_down, "List Prometheus scrape targets that are not up.", S()),
 "docker_ps": (docker_ps, "List containers (name, state, status, image). all=true includes stopped.", S(all={"type": "boolean"})),
 "docker_inspect": (docker_inspect, "Short state of one container: health, restarts, exit code, OOM.", {**S(name={"type": "string"}), "required": ["name"]}),
 "docker_logs": (docker_logs, "Last N log lines of a container (max 200, output capped).", {**S(name={"type": "string"}, tail={"type": "integer"}), "required": ["name"]}),
 "docker_stats": (docker_stats, "One CPU/memory sample for a container.", {**S(name={"type": "string"}), "required": ["name"]}),
}

def reply(i, result=None, error=None):
    m = {"jsonrpc": "2.0", "id": i}
    m["error" if error else "result"] = error or result
    sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()

for line in sys.stdin:
    try:
        m = json.loads(line)
    except Exception:
        continue
    i, meth = m.get("id"), m.get("method")
    if meth == "initialize":
        reply(i, {"protocolVersion": m["params"].get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "homelab", "version": "1.0"}})
    elif meth == "tools/list":
        reply(i, {"tools": [{"name": k, "description": v[1], "inputSchema": v[2]} for k, v in TOOLS.items()]})
    elif meth == "tools/call":
        p = m["params"]; t = TOOLS.get(p.get("name"))
        if not t:
            reply(i, error={"code": -32602, "message": "unknown tool"}); continue
        try:
            txt = clip(str(t[0](**(p.get("arguments") or {}))))
            reply(i, {"content": [{"type": "text", "text": txt}]})
        except Exception as e:
            reply(i, {"content": [{"type": "text", "text": f"error: {type(e).__name__}: {e}"[:300]}], "isError": True})
    elif meth == "ping":
        reply(i, {})
    elif i is not None:
        reply(i, error={"code": -32601, "message": "method not found"})
