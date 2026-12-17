import importlib.machinery, importlib.util, json, os, sys, tempfile, threading, time, unittest, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..")
sys.path.insert(0, SRC)
T = tempfile.mkdtemp()
os.environ.update(NUC_IDLE_REGISTRY=T + "/reg.json", NUC_IDLE_OUT=T + "/out", NUC_IDLE_CMD=T + "/cmd",
                  NUC_IDLE_MANAGED=T + "/managed.list", NUC_IDLE_FAKE_DOCKER=T + "/docker.json", NUC_IDLE_PORT="18100")
import nucconf
nucconf.CONFIG = T + "/config.json"; nucconf.OUT_DIR = T + "/out"; nucconf.EVENTS = T + "/out/events.jsonl"
loader = importlib.machinery.SourceFileLoader("nuc_idle", os.path.join(SRC, "nuc-idle"))
idle = importlib.util.module_from_spec(importlib.util.spec_from_loader("nuc_idle", loader)); loader.exec_module(idle)
idle.alert = lambda *a: None
os.makedirs(T + "/cmd"); os.makedirs(T + "/out")


def setup(mode="live", enabled=True, idle_min=30):
    json.dump({"apps": {"web": {"title": "Web", "containers": ["idle-a"], "ignore_paths": ["/healthcheck"]},
                        "evil": {"title": "Evil", "containers": ["pihole"]}}}, open(T + "/reg.json", "w"))
    json.dump({"idle-a": "running", "pihole": "running"}, open(T + "/docker.json", "w"))
    json.dump({"idle": {"mode": mode, "apps": {"web": {"enabled": enabled, "idle_min": idle_min}}}}, open(T + "/config.json", "w"))
    idle.state.clear(); idle.state.update({"apps": {}, "held": []})
    idle.registry = idle.load_registry()


def dock(n): return json.load(open(T + "/docker.json"))[n]
def age(name, secs): idle.state["apps"][name]["last_used"] = time.time() - secs


class Logic(unittest.TestCase):
    def test_protected_container_in_registry_is_ignored(self):
        setup(); self.assertNotIn("evil", idle.registry); self.assertIn("web", idle.registry)

    def test_observe_never_stops(self):
        setup("observe"); idle.tick(); age("web", 4000); idle.tick()
        self.assertEqual(dock("idle-a"), "running"); self.assertTrue(idle.state["apps"]["web"].get("would_sleep"))

    def test_live_sleeps_after_idle_and_not_before(self):
        setup("live"); idle.tick(); age("web", 600); idle.tick(); self.assertEqual(dock("idle-a"), "running")
        age("web", 1900); idle.tick(); self.assertEqual(dock("idle-a"), "exited"); self.assertIn("web", idle.state["held"])
        self.assertIn("idle-a", open(T + "/managed.list").read())

    def test_disabled_app_never_sleeps(self):
        setup("live", enabled=False); idle.tick(); age("web", 99999); idle.tick(); self.assertEqual(dock("idle-a"), "running")

    def test_off_wakes_everything_held(self):
        setup("live"); idle.tick(); age("web", 4000); idle.tick(); self.assertEqual(dock("idle-a"), "exited")
        json.dump({"idle": {"mode": "off"}}, open(T + "/config.json", "w")); idle.tick()
        self.assertEqual(dock("idle-a"), "running"); self.assertEqual(idle.state["held"], [])
        self.assertEqual(open(T + "/managed.list").read(), "")

    def test_corrupt_config_falls_back_to_observe(self):
        setup("live"); open(T + "/config.json", "w").write("{not json"); idle.tick(); age("web", 99999); idle.tick()
        self.assertEqual(dock("idle-a"), "running")

    def test_manual_start_clears_hold(self):
        setup("live"); idle.tick(); age("web", 4000); idle.tick()
        d = json.load(open(T + "/docker.json")); d["idle-a"] = "running"; json.dump(d, open(T + "/docker.json", "w"))
        idle.tick(); self.assertEqual(idle.state["held"], [])

    def test_commands(self):
        setup("live"); idle.tick()
        def cmd(**k): json.dump(dict(k, ts=time.time()), open(T + "/cmd/%d-%s.json" % (time.time()*1000, os.urandom(3).hex()), "w"))
        cmd(cmd="sleep", app="web"); idle.tick(); self.assertEqual(dock("idle-a"), "exited")
        cmd(cmd="wake", app="web"); idle.tick(); time.sleep(2.5); self.assertEqual(dock("idle-a"), "running")
        json.dump({"cmd": "sleep", "app": "web", "ts": time.time() - 9999}, open(T + "/cmd/1-aaaaaa.json", "w")); idle.tick()
        self.assertEqual(dock("idle-a"), "running"); self.assertEqual(os.listdir(T + "/cmd"), [])
        cmd(cmd="sleep", app="pihole"); idle.tick(); self.assertEqual(dock("pihole"), "running")

    def test_sleep_cmd_ignored_in_observe(self):
        setup("observe"); idle.tick(); json.dump({"cmd": "sleep", "app": "web", "ts": time.time()}, open(T + "/cmd/z.json", "w")); idle.tick()
        self.assertEqual(dock("idle-a"), "running")

    def test_refuses_protected_even_if_called(self):
        self.assertEqual(idle.stop_container("pihole")[0], 1); self.assertEqual(idle.stop_container("nginx")[0], 1)
        self.assertEqual(idle.stop_container("../etc")[0], 1)


class Race(unittest.TestCase):
    def test_request_during_stop_wakes_after(self):
        setup("live"); idle.tick()
        orig = idle.stop_container
        def slow(n):
            r = orig(n); time.sleep(1.5); return r
        idle.stop_container = slow
        try:
            threading.Thread(target=idle.sleep_app, args=("web", "t")).start(); time.sleep(0.3)
            self.assertEqual(idle.state["apps"]["web"]["state"], "sleeping")
            with idle.lock: idle.state["apps"]["web"]["wake_after_sleep"] = True   # what a ping during the stop does
            time.sleep(4.5)
        finally:
            idle.stop_container = orig
        self.assertEqual(dock("idle-a"), "running"); self.assertEqual(idle.state["apps"]["web"]["state"], "awake")


class CmdDir(unittest.TestCase):
    def test_symlinked_cmd_dir_is_never_followed(self):
        setup("live")
        victim = T + "/victim"; os.makedirs(victim); open(victim + "/keep.json", "w").write("{}"); open(victim + "/1-aaaaaa.json", "w").write("{}")
        real = os.environ["NUC_IDLE_CMD"]
        os.rename(real, real + ".real"); os.symlink(victim, real)
        try:
            idle.process_commands(nucconf.load_config())
        finally:
            os.unlink(real); os.rename(real + ".real", real)
        self.assertEqual(sorted(os.listdir(victim)), ["1-aaaaaa.json", "keep.json"])

    def test_junk_commands_do_not_break_the_batch(self):
        setup("live")
        d = os.environ["NUC_IDLE_CMD"]
        for n, body in (("1-aaaaaa", '{"cmd":"wake","app":["x"],"ts":"zz"}'), ("2-bbbbbb", "not json"), ("3-cccccc", '{"cmd":"test_notify","ts":%f}' % time.time())):
            open(f"{d}/{n}.json", "w").write(body)
        open(d + "/notes.txt", "w").write("x")
        idle.process_commands(nucconf.load_config())
        self.assertEqual(sorted(os.listdir(d)), ["notes.txt"]); os.unlink(d + "/notes.txt")


class Config(unittest.TestCase):
    def test_validation_clamps_and_defaults(self):
        d = nucconf.validate({"guard": {"temp": [99, 50, 10], "mem": [1, 2, 3], "throttle_cpus": 99, "enabled": "yes"},
                              "watchdog": {"dns": "no", "maintenance": True}, "idle": {"mode": "rm -rf", "apps": {"a": {"idle_min": 1, "enabled": True}}}})
        self.assertEqual(d["guard"]["temp"], [80, 88, 95]); self.assertEqual(d["guard"]["mem"], [2048, 1024, 512])
        self.assertEqual(d["guard"]["throttle_cpus"], 0.5); self.assertTrue(d["guard"]["enabled"])
        self.assertTrue(d["watchdog"]["dns"]); self.assertTrue(d["watchdog"]["maintenance"])
        self.assertEqual(d["idle"]["mode"], "observe"); self.assertEqual(d["idle"]["apps"]["a"]["idle_min"], 30)
        self.assertEqual(nucconf.validate("junk"), nucconf.DEFAULTS); self.assertEqual(nucconf.validate(None), nucconf.DEFAULTS)

    def test_symlink_and_oversize_rejected(self):
        os.symlink("/etc/passwd", T + "/link.json"); self.assertIsNone(nucconf.read_json_safe(T + "/link.json"))
        open(T + "/big.json", "w").write(" " * 70000); self.assertIsNone(nucconf.read_json_safe(T + "/big.json"))
        self.assertIsNone(nucconf.read_json_safe(T + "/missing.json"))
        self.assertEqual(nucconf.load_config(T + "/nope.json"), nucconf.DEFAULTS)


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup("live")
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 18100), idle.H); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()

    def get(self, path, **h):
        try:
            r = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18100" + path, headers=h), timeout=5)
            return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_ping_marks_use_and_wakes(self):
        setup("live"); idle.tick(); age("web", 4000); idle.tick(); self.assertEqual(dock("idle-a"), "exited")
        self.assertEqual(self.get("/ping/web", **{"X-Orig-UA": "Mozilla", "X-Orig-URI": "/"})[0], 204); time.sleep(2.5)
        self.assertEqual(dock("idle-a"), "running")

    def test_kuma_and_health_paths_do_not_count(self):
        setup("live"); idle.tick(); age("web", 4000)
        self.get("/ping/web", **{"X-Orig-UA": "Uptime-Kuma/1.23", "X-Orig-URI": "/"}); self.get("/ping/web", **{"X-Orig-UA": "Mozilla", "X-Orig-URI": "/healthcheck"})
        self.assertGreater(time.time() - idle.state["apps"]["web"]["last_used"], 3000)

    def test_wake_page_and_kuma_gets_503_without_waking(self):
        setup("live"); idle.tick(); age("web", 4000); idle.tick(); self.assertEqual(dock("idle-a"), "exited")
        c, body = self.get("/wake/web", **{"X-Orig-UA": "Uptime-Kuma/1", "X-Orig-Accept": "*/*"}); self.assertEqual(c, 503); time.sleep(1.5); self.assertEqual(dock("idle-a"), "exited")
        c, body = self.get("/wake/web", **{"X-Orig-UA": "Mozilla", "X-Orig-Accept": "text/html"}); self.assertEqual(c, 503); self.assertIn("Waking up", body); time.sleep(2.5)
        self.assertEqual(dock("idle-a"), "running")

    def test_unknown_or_malformed_app(self):
        setup("live")
        for p in ("/ping/nope", "/wake/evil", "/ping/..%2f..", "/x"): self.assertEqual(self.get(p)[0], 404)


if __name__ == "__main__":
    unittest.main(verbosity=1)
