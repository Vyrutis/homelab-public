"""Server-side regression tests (temp data dir, nothing live is touched): python3 -I unit.py <server.py>"""
import json, os, pathlib, re, sys, tempfile
T = tempfile.mkdtemp(); os.environ["CLAUDE_PROJECTS_DATA"] = T
p = sys.argv[1]; src = open(p).read(); src = src[:src.rindex("ThreadingHTTPServer(")]
ns = {"__name__": "srv", "__file__": p}; exec(src, ns)
res = []
def ok(n, c): res.append(("PASS " if c else "FAIL ") + n)
# compaction / local command notes
sn = ns["_sys_note"]
ok("compact note shows tokens saved", sn({"subtype": "compact_boundary", "compactMetadata": {"preTokens": 150000, "postTokens": 12000}}) == "Compacted. Saved 138,000 tokens (150,000 to 12,000).")
ok("compact note without postTokens still says compacted", sn({"subtype": "compact_boundary", "compactMetadata": {"preTokens": 9}}).startswith("Compacted."))
ok("empty local command output makes no note", sn({"subtype": "local_command", "content": "<local-command-stdout></local-command-stdout>"}) is None)
# pending window names move onto the chat
ok("fresh-window rename accepted", ns["chat_set"]("homelab", "", {"slot": 2, "name": "My chat"})[0] == 200)
ok("name kept while there is no transcript", ns["win_names_promote"]("homelab", 2, "") == "My chat")
tp = "/x/aaaaaaaa-1111-2222-3333-444444444444.jsonl"
ok("name moves once the transcript exists", ns["win_names_promote"]("homelab", 2, tp) == "" and json.load(open(T + "/names.json"))["aaaaaaaa-1111-2222-3333-444444444444"]["name"] == "My chat")
ok("pending entry is removed after the move", json.load(open(T + "/winnames.json")) == {})
# transcript parsing: /clear note and compaction note appear in order
d = pathlib.Path(T) / "chats"; d.mkdir()
f = d / "bbbbbbbb-1111-2222-3333-444444444444.jsonl"
f.write_text("\n".join(json.dumps(x) for x in [
    {"type": "user", "message": {"role": "user", "content": "<command-name>/clear</command-name>\n<command-message>clear</command-message>"}},
    {"type": "system", "subtype": "local_command", "content": "<local-command-stdout></local-command-stdout>"},
    {"type": "user", "message": {"role": "user", "content": "hello"}},
    {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"preTokens": 100, "postTokens": 40}},
    {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "hi"}]}}]))
ns["transcript_file"] = lambda *a: f
ns["PROJ"] = pathlib.Path(T); (pathlib.Path(T) / "homelab" / ".git").mkdir(parents=True)
code, r = ns["read_chat"]("homelab", 1, None)
seq = [(m["k"], m["t"][:12]) for m in r["messages"]]
ok("read_chat order: cleared note, prompt, compact note, answer", seq == [("note", "Conversation"), ("text", "hello"), ("note", "Compacted. S"), ("text", "hi")])
# a window started with --resume stands for that chat until its statusline reports a transcript
cid = "cccccccc-1111-2222-3333-444444444444"
(pathlib.Path(T) / "chats" / (cid + ".jsonl")).write_text("{}")
ns["chat_file"] = lambda n, c: (pathlib.Path(T) / "chats" / (c + ".jsonl")) if c == cid else None
ns["winres_set"]("p-homelab+2", cid)
o = {}; ns["_winres_apply"](o, {"p-homelab+2"})
ok("resumed window reports its chat before any statusline", o.get("p-homelab+2", {}).get("tp", "").endswith(cid + ".jsonl"))
o = {"p-homelab+2": {"tp": "/x/real.jsonl"}}; ns["_winres_apply"](o, {"p-homelab+2"})
ok("a real transcript path wins over the hint", o["p-homelab+2"]["tp"] == "/x/real.jsonl")
ns["_winres_apply"]({}, set())
ok("hint of a closed window is dropped", json.load(open(T + "/winres.json")) == {})

print("\n".join(res)); sys.exit(1 if any(x.startswith("FAIL") for x in res) else 0)
