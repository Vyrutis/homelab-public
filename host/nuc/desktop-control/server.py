#!/usr/bin/env python3
"""Tiny wake/shutdown panel for the desktop (desktop). Bound to 127.0.0.1, fronted by nginx basic auth."""
import json, re, shutil, socket, subprocess, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

MAC = "00:00:00:00:00:00"
LAN_IP = "192.168.1.20"
TS_IP = "100.64.0.3"
BCAST = "192.168.1.255"

PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>desktop</title>
<style>body{font:18px system-ui;background:#111;color:#eee;max-width:420px;margin:12vh auto;padding:0 20px;text-align:center}
button{display:block;width:100%;padding:18px;margin:14px 0;font-size:20px;border:0;border-radius:12px;color:#fff}
#w{background:#2d7d46}#o{background:#a33}#s{font-size:22px;margin-bottom:24px}#m{min-height:3em;color:#9ab}
.dlg-scrim{position:fixed;inset:0;background:#0a0b0fcc;display:flex;align-items:center;justify-content:center;z-index:20;padding:20px}
.dlg{max-width:380px;width:100%;background:#262a33;border:1px solid #343947;border-radius:20px;padding:22px 22px 18px;box-shadow:0 14px 40px #0008;text-align:left}
.dlg p{margin:0 0 18px;font-size:16px;font-weight:600;line-height:1.35;color:#e6e9f0}
.dlg-b{display:flex;gap:10px;justify-content:flex-end}
.dlg-b button{display:inline-block;width:auto;margin:0;border-radius:999px;padding:9px 20px;font-size:15px;font-weight:600;border:1px solid #343947;background:#262a33;color:#e6e9f0;font-family:inherit}
.dlg-b .dlg-ok{background:#9db8f5;color:#12161f;border-color:transparent}
</style>
<div id=s>checking...</div>
<button id=w onclick="act('wake')">Wake desktop</button>
<button id=o onclick="dlg('Shut down the desktop?','Shut down').then(v=>v&&act('off'))">Shut down desktop</button>
<div id=m></div>
<script>
function dlg(msg, ok) {
  return new Promise(res => {
    const o = document.createElement("div"); o.className = "dlg-scrim";
    o.innerHTML = '<div class="dlg" role="alertdialog" aria-modal="true"><p></p><div class="dlg-b"><button type="button" class="dlg-no">Cancel</button><button type="button" class="dlg-ok"></button></div></div>';
    o.querySelector("p").textContent = msg; o.querySelector(".dlg-ok").textContent = ok || "Confirm";
    const done = v => { document.removeEventListener("keydown", key, true); o.remove(); res(v); };
    const key = e => { if (e.key === "Escape") { e.preventDefault(); done(false); } };
    o.onclick = e => { if (e.target === o || e.target.closest(".dlg-no")) done(false); else if (e.target.closest(".dlg-ok")) done(true); };
    document.addEventListener("keydown", key, true); document.body.append(o); o.querySelector(".dlg-no").focus();
  });
}
async function st(){try{let r=await (await fetch('status')).json();document.getElementById('s').textContent='Desktop is '+(r.up?'ON':'OFF')}catch(e){}}
async function act(a){document.getElementById('m').textContent='...';
 let r=await fetch(a,{method:'POST'});let j=await r.json();document.getElementById('m').textContent=j.message;setTimeout(st,4000)}
st();setInterval(st,10000)
</script>"""

def up():
    return subprocess.run(["ping", "-c1", "-W1", LAN_IP], capture_output=True).returncode == 0

def wake():
    pkt = b"\xff" * 6 + bytes.fromhex(MAC.replace(":", "")) * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for port in (9, 7):
        s.sendto(pkt, (BCAST, port))
    s.close()
    return "Magic packet sent. It can take about 30 seconds to boot."

def off():
    if not up():
        return "Desktop already looks off."
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", f"user@{TS_IP}",
                        "~/.local/bin/remote-poweroff"], capture_output=True, text=True, timeout=20)
    out = (r.stdout + r.stderr).strip()
    return out or f"ssh exit {r.returncode}"

def _arr_queue(port, name):
    try:
        k = re.search(r"<ApiKey>(\w+)</ApiKey>", open(f"/srv/arr/{name}/config.xml").read()).group(1)
        r = urllib.request.Request(f"http://127.0.0.1:{port}/api/v3/queue/status", headers={"X-Api-Key": k})
        return json.load(urllib.request.urlopen(r, timeout=4)).get("totalCount", 0)
    except Exception:
        return None

def summary():
    """Read-only status for Siri Shortcuts: one short sentence per line."""
    q = [_arr_queue(8989, "sonarr"), _arr_queue(7878, "radarr")]
    dl = "unknown" if None in q else str(sum(q))
    def free(path):
        u = shutil.disk_usage(path)
        return f"{u.free / 1e12:.1f} TB" if u.free >= 1e12 else f"{u.free / 1e9:.0f} GB"
    return "\n".join([
        "Desktop is " + ("on" if up() else "off") + ".",
        f"Downloads in queue: {dl}.",
        f"Media disk free: {free('/data')}. System disk free: {free('/')}.",
    ])

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.rstrip("/").endswith("/summary"):
            self._send(200, summary(), "text/plain; charset=utf-8")
        elif self.path.endswith("/status"):
            self._send(200, json.dumps({"up": up()}))
        else:
            self._send(200, PAGE, "text/html")
    def do_POST(self):
        p = self.path.rstrip("/").split("/")[-1]
        try:
            msg = wake() if p == "wake" else off() if p == "off" else "unknown action"
        except Exception as e:
            msg = f"error: {e}"
        self._send(200, json.dumps({"message": msg}))
    def log_message(self, *a): pass

HTTPServer(("127.0.0.1", 8091), H).serve_forever()
