#!/usr/bin/env python3
"""Notes store and command line for the notes apps (desktop widget, Super+N panel, full app).

One JSON file, NOTES (~/Documents/notes.json), holds everything:
  tabs   [{id, name, appOnly?}]  "tasks" is built in; "All" and the graveyard are views, not tabs;
                                 appOnly tabs (Claude: what the user has to check) are listed only in the full app
  notes  [{id, text, tab, done, created, doneAt, blocked?, tags?}]
         tags: list of short labels, shown and edited only in the full app. "WIP" = Claude is working on it,
         "Approval" = waits for the user (input / testing / approval); both are dropped when a note is ticked.
         array order = display order everywhere; tab is a tab id or null (only shown in All);
         done notes are the graveyard (only the full app lists them).

Every change is one small operation applied to the *latest* file under a lock and written
atomically, so the three Quickshell views and this CLI can't overwrite each other.

For Claude ("go through my tasks"):
  notes-ctl.py tasks                  open notes in the Tasks tab, in the user's order, with ids
  notes-ctl.py done <id|text>         tick one (it moves to the graveyard)
  notes-ctl.py add "text" [--tab Tasks]   (new notes go to the bottom; --top puts one first)
  notes-ctl.py block <id|text>        mark a task that can't be done: a slight red tint, no comment, no new note
  notes-ctl.py unblock <id|text>
  notes-ctl.py wip <id|text>...       tag the tasks you are working on "WIP" (right after reading them; ticking removes it)
  notes-ctl.py approval <id|text>...  tag tasks that need the user's input/testing/approval ("unwip"/"unapproval" remove)
  notes-ctl.py tag <Tag> <id|text>... / untag <Tag> <id|text>...   any other label
  notes-ctl.py tab-hide <tab> / tab-show <tab>   hide a tab from the desktop widget and the Super+N panel (only the full app lists it)
Other commands: list, edit, undone, delete, move, tab-add/-rename/-delete, graveyard, migrate,
apply (JSON list of operations; what the Quickshell UIs call).
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import secrets
import sys
import time

NOTES = os.environ.get("NOTES_FILE") or os.path.expanduser("~/Documents/notes.json")
OLD_NOTEPAD = os.path.expanduser("~/Documents/notepad.md")
TASKS = "tasks"
STATUS_TAGS = ("WIP", "Approval")           # canonical spelling; dropped when a note is ticked
MAX_TAG = 24


class NotesError(Exception):
    pass


def new_id(prefix="n"):
    return prefix + secrets.token_hex(4)


def empty():
    return {"version": 1, "rev": 0, "tabs": [{"id": TASKS, "name": "Tasks"}], "notes": []}


def read(path=None):
    """The file as a dict; a missing file is an empty store, an unreadable one is an error
    (never start empty and overwrite something we could not parse)."""
    try:
        with open(path or NOTES, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return empty()
    except (OSError, ValueError) as e:
        raise NotesError(f"can't read {path or NOTES}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("notes"), list):
        raise NotesError(f"{path or NOTES} is not a notes file")
    data.setdefault("tabs", [])
    if not any(t.get("id") == TASKS for t in data["tabs"]):
        data["tabs"].insert(0, {"id": TASKS, "name": "Tasks"})
    return data


def write(data, path=None):
    path = path or NOTES
    data["rev"] = int(data.get("rev", 0)) + 1
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):                    # one step of undo if something ever goes wrong
        with contextlib.suppress(OSError):
            with open(path, "rb") as src, open(path + ".prev", "wb") as dst:
                dst.write(src.read())
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


@contextlib.contextmanager
def locked(path=None):
    path = path or NOTES
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        yield


# --- lookups ------------------------------------------------------------------------------

def find_note(data, ref):
    """Note by id, unique id prefix, or unique text fragment (open notes first)."""
    ref = str(ref)
    for n in data["notes"]:
        if n["id"] == ref:
            return n
    cands = [n for n in data["notes"] if n["id"].startswith(ref)] if len(ref) >= 3 else []
    if not cands:
        low = ref.lower()
        cands = [n for n in data["notes"] if low in n["text"].lower()]
        if len(cands) > 1:
            cands = [n for n in cands if not n["done"]] or cands
    if len(cands) == 1:
        return cands[0]
    raise NotesError(f"no note matches '{ref}'" if not cands else
                     f"'{ref}' matches {len(cands)} notes: " + ", ".join(n["id"] for n in cands[:6]))


def exact_note(data, nid):
    """Operations from the UIs carry exact ids; a stale one (the note was deleted meanwhile) is an error."""
    for n in data["notes"]:
        if n["id"] == nid:
            return n
    raise NotesError(f"no note '{nid}'")


def tab_or_none(data, ref):
    """Tab id for an operation; a stale one (tab deleted meanwhile) means unfiled."""
    try:
        return find_tab(data, ref) if ref else None
    except NotesError:
        return None


def find_tab(data, ref):
    """Tab id for an id or a (case-insensitive) name; None for ''/None/'all'."""
    if ref in (None, "", "all", "All", "none"):
        return None
    for t in data["tabs"]:
        if t["id"] == ref or t["name"].lower() == str(ref).lower():
            return t["id"]
    raise NotesError(f"no tab '{ref}'")


def tab_of(data, ref):
    tid = find_tab(data, ref)
    return next((t for t in data["tabs"] if t["id"] == tid), None)


# --- operations ---------------------------------------------------------------------------

def place(notes, note, before=None, after=None, to=None):
    """Put `note` (already removed from `notes`) at a position in the global order."""
    i = next((k for k, n in enumerate(notes) if n["id"] == before), None) if before else None
    j = next((k for k, n in enumerate(notes) if n["id"] == after), None) if after else None
    if i is not None:
        notes.insert(i, note)
    elif j is not None:
        notes.insert(j + 1, note)
    elif to == "top":                           # (a stale anchor falls back to the default spot)
        notes.insert(0, note)
    else:
        notes.append(note)


def op_add(data, o):
    tab = tab_or_none(data, o.get("tab"))
    text = str(o.get("text", ""))
    if not text.strip():
        raise NotesError("empty note")
    if any(n["id"] == o.get("id") for n in data["notes"]):
        return                                  # replayed op
    note = {"id": o.get("id") or new_id(), "text": text, "tab": tab,
            "done": bool(o.get("done", False)), "created": o.get("created") or int(time.time()),
            "doneAt": int(o.get("at") or time.time()) if o.get("done") else None}
    place(data["notes"], note, o.get("before"), o.get("after"), o.get("to", "bottom"))


def op_edit(data, o):
    n = exact_note(data, o["id"])
    if not str(o["text"]).strip():
        raise NotesError("empty note (delete it instead)")
    n["text"] = str(o["text"])


def clean_tag(t):
    t = " ".join(str(t).split())
    if not t or len(t) > MAX_TAG or any(ord(c) < 32 for c in t):
        raise NotesError(f"bad tag '{t}'")
    return next((b for b in STATUS_TAGS if b.lower() == t.lower()), t)


def set_tags(n, tags):
    if tags:
        n["tags"] = tags
    else:
        n.pop("tags", None)


def op_done(data, o):
    n = exact_note(data, o["id"])
    done = bool(o.get("done", True))
    if n["done"] != done:
        n["done"] = done
        n["doneAt"] = int(o.get("at") or time.time()) if done else None
    if done:
        n.pop("blocked", None)                  # a finished task is no longer stuck
        set_tags(n, [x for x in n.get("tags", []) if x not in STATUS_TAGS])


def op_tag(data, o):
    """Add (on, the default) or remove a label; case-insensitive, WIP/Approval keep their spelling."""
    n = exact_note(data, o["id"])
    tag = clean_tag(o["tag"])
    low = tag.lower()
    tags = [x for x in n.get("tags", []) if isinstance(x, str)]
    if o.get("on", True):
        if (n["done"] and tag in STATUS_TAGS) or any(x.lower() == low for x in tags):
            return                              # a finished note carries no status; already tagged
        tags.append(tag)
    else:
        tags = [x for x in tags if x.lower() != low]
    set_tags(n, tags)


def op_block(data, o):
    """Mark a task as one that could not be done (a slight red tint in the apps), or clear the mark."""
    n = exact_note(data, o["id"])
    if o.get("blocked", True) and not n["done"]:
        n["blocked"] = True
    else:
        n.pop("blocked", None)


def op_move(data, o):
    n = exact_note(data, o["id"])
    i = data["notes"].index(n)
    data["notes"].remove(n)
    if "tab" in o:
        n["tab"] = tab_or_none(data, o["tab"])
    if not o.get("before") and not o.get("after") and not o.get("to"):
        data["notes"].insert(i, n)              # only the tab changes: same place in the order
        return
    place(data["notes"], n, o.get("before"), o.get("after"), o.get("to"))


def op_delete(data, o):
    data["notes"].remove(exact_note(data, o["id"]))


def op_tab_add(data, o):
    name = str(o["name"]).strip()
    if not name:
        raise NotesError("empty tab name")
    if any(t["name"].lower() == name.lower() for t in data["tabs"]) or name.lower() in ("all", "graveyard"):
        raise NotesError(f"tab '{name}' exists")
    if any(t["id"] == o.get("id") for t in data["tabs"]):
        return
    tab = {"id": o.get("id") or new_id("t"), "name": name}
    if o.get("appOnly"):
        tab["appOnly"] = True
    data["tabs"].append(tab)


def op_tab_rename(data, o):
    t = tab_of(data, o["id"])
    if not t or t["id"] == TASKS:
        raise NotesError("that tab can't be renamed")
    name = str(o["name"]).strip()
    if not name or any(x is not t and x["name"].lower() == name.lower() for x in data["tabs"]):
        raise NotesError(f"bad tab name '{name}'")
    t["name"] = name


def op_tab_hide(data, o):
    """Hide (default) or show a tab outside the full app: the appOnly flag, the same one the Claude tab uses."""
    t = tab_of(data, o["id"])
    if not t or t["id"] == TASKS:
        raise NotesError("that tab can't be hidden")
    if o.get("hidden", True):
        t["appOnly"] = True
    else:
        t.pop("appOnly", None)


def op_tab_delete(data, o):
    t = tab_of(data, o["id"])
    if not t or t["id"] == TASKS:
        raise NotesError("that tab can't be deleted")
    data["tabs"].remove(t)
    for n in data["notes"]:                     # its notes stay, unfiled (visible in All)
        if n["tab"] == t["id"]:
            n["tab"] = None


def op_tab_move(data, o):
    t = tab_of(data, o["id"])
    data["tabs"].remove(t)
    ref = o.get("before") or o.get("after")
    i = next((k for k, x in enumerate(data["tabs"]) if x["id"] == ref), None)
    if i is None:
        data["tabs"].append(t)
    else:
        data["tabs"].insert(i + (1 if o.get("after") else 0), t)
    # the built-in tab stays first
    data["tabs"].sort(key=lambda x: x["id"] != TASKS)


def op_clear_graveyard(data, _o):
    data["notes"][:] = [n for n in data["notes"] if not n["done"]]


OPS = {"add": op_add, "edit": op_edit, "done": op_done, "block": op_block, "tag": op_tag, "move": op_move, "delete": op_delete,
       "tab_add": op_tab_add, "tab_rename": op_tab_rename, "tab_delete": op_tab_delete, "tab_hide": op_tab_hide,
       "tab_move": op_tab_move, "clear_graveyard": op_clear_graveyard}


SYNC_DIR = os.environ.get("NOTES_SYNC_DIR") or os.path.expanduser("~/.local/state/notes-sync")


def sync_active(path=None):
    """notes-sync (scripts/notes-sync.py) is set up for this notes file: its `enabled` marker holds the file's real path."""
    try:
        with open(os.path.join(SYNC_DIR, "enabled"), encoding="utf-8") as f:
            return os.path.realpath(f.read().strip()) == os.path.realpath(path or NOTES)
    except OSError:
        return False


def apply_ops(ops, path=None, log=True):
    """Apply a list of operations to the latest file. A bad operation is reported and skipped
    (the UIs are optimistic, so a stale one – a note someone just deleted – must not block the rest).
    With notes-sync set up, every operation that applied is appended to its outbox (same lock) and a sync is kicked off."""
    errors = []
    applied = []
    with locked(path):
        data = read(path)
        for o in ops:
            try:
                o.setdefault("at", int(time.time()))    # replays on other computers reuse this time
                if o["op"] == "add":            # fix id/time now so every computer replays the same note
                    o.setdefault("id", new_id())
                    o.setdefault("created", int(time.time()))
                elif o["op"] == "tab_add":
                    o.setdefault("id", new_id("t"))
                OPS[o["op"]](data, o)
                applied.append(o)
            except (NotesError, KeyError, ValueError) as e:
                errors.append(f"{o.get('op')}: {e}")
        write(data, path)
        logged = bool(log and applied and sync_active(path))
        if logged:
            with open(os.path.join(SYNC_DIR, "outbox.jsonl"), "a", encoding="utf-8") as f:
                for o in applied:
                    f.write(json.dumps(o, ensure_ascii=False) + "\n")
    if logged and not os.environ.get("NOTES_SYNC_NO_TRIGGER"):
        with contextlib.suppress(OSError):      # push soon; failure is fine, the timer and the next boot catch up
            import subprocess
            subprocess.Popen(["systemctl", "--user", "start", "--no-block", "notes-sync.service"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return errors


# --- migration from the old notepad.md ---------------------------------------------------------

TASK_LINE = re.compile(r"^(\s*)[-*] \[( |x|X)\](?: (.*))?$")


def parse_markdown(text, stamp):
    """notepad.md -> notes in file order. Task lines become Tasks notes (ticked ones are done,
    so they land in the graveyard), indented lines continue the previous note, and other text
    (blank-line separated blocks) becomes unfiled notes."""
    notes, block = [], []

    def flush():
        if block:
            notes.append(("note", "\n".join(block).strip(), False))
            block.clear()

    for line in text.splitlines():
        m = TASK_LINE.match(line)
        if m:
            flush()
            notes.append(("task", (m.group(3) or "").strip(), m.group(2) != " "))
        elif not line.strip():
            flush()
        elif line[:1] in " \t" and notes and notes[-1][0] == "task" and not block:
            kind, t, d = notes[-1]
            notes[-1] = (kind, t + "\n" + line.strip(), d)
        else:
            block.append(line.rstrip())
    flush()
    out = []
    for kind, t, d in notes:
        if not t:
            continue
        out.append({"id": new_id(), "text": t, "tab": TASKS if kind == "task" else None,
                    "done": d, "created": stamp, "doneAt": stamp if d else None})
    return out


def migrate(src=None, path=None):
    src = src or OLD_NOTEPAD
    with locked(path):
        if os.path.exists(path or NOTES):
            raise NotesError(f"{path or NOTES} already exists; not importing again")
        text = open(src, encoding="utf-8").read()
        data = empty()
        data["notes"] = parse_markdown(text, int(os.path.getmtime(src)))
        write(data, path)
    open_n = sum(1 for n in data["notes"] if n["tab"] == TASKS and not n["done"])
    done_n = sum(1 for n in data["notes"] if n["done"])
    plain = sum(1 for n in data["notes"] if n["tab"] is None)
    return open_n, done_n, plain


# --- command line -----------------------------------------------------------------------

def tag_str(n):
    return "".join(f" [{t}]" for t in n.get("tags", []))


def fmt(n, data):
    tabs = {t["id"]: t["name"] for t in data["tabs"]}
    where = tabs.get(n["tab"], "-") if n["tab"] else "-"
    flag = "x" if n["done"] else ("!" if n.get("blocked") else " ")
    text = n["text"].replace("\n", "\n        ")
    return f"[{flag}] {n['id']}  ({where}){tag_str(n)}  {text}"


def cmd_list(a):
    data = read()
    tab = find_tab(data, a.tab) if a.tab else None
    rows = [n for n in data["notes"]
            if (n["done"] if a.graveyard else (not n["done"] or a.all))
            and (not a.tab or n["tab"] == tab)]
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for n in rows:
            print(fmt(n, data))
        if not rows:
            print("(none)")


def cmd_tasks(a):
    data = read()
    rows = [n for n in data["notes"] if n["tab"] == TASKS and not n["done"]]
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    print(f"Open tasks in the Tasks tab ({len(rows)}), in the user's order:")
    for i, n in enumerate(rows, 1):
        print(f"{i:>3}. {n['id']}{'  [blocked]' if n.get('blocked') else ''}{tag_str(n)}  {n['text'].replace(chr(10), chr(10) + '           ')}")
    if not rows:
        print("  (nothing open)")
    done = sum(1 for n in data["notes"] if n["tab"] == TASKS and n["done"])
    print(f"({done} completed task(s) in the graveyard; tick one with: notes-ctl.py done <id>)")


TAG_SHORTCUTS = {"wip": ("WIP", True), "unwip": ("WIP", False),
                 "approval": ("Approval", True), "unapproval": ("Approval", False)}


def one_op(o):
    errs = apply_ops([o])
    if errs:
        sys.exit("notes-ctl: " + "; ".join(errs))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list"); s.add_argument("--tab"); s.add_argument("--all", action="store_true")
    s.add_argument("--graveyard", action="store_true"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("tasks"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("add"); s.add_argument("text"); s.add_argument("--tab")
    s.add_argument("--top", action="store_true", help="before the others (default: at the bottom)")
    s = sub.add_parser("edit"); s.add_argument("ref"); s.add_argument("text")
    for name in ("done", "undone", "delete", "block", "unblock"):
        s = sub.add_parser(name); s.add_argument("refs", nargs="+")
    for name, _tag in TAG_SHORTCUTS.items():
        s = sub.add_parser(name); s.add_argument("refs", nargs="+")
    for name in ("tag", "untag"):
        s = sub.add_parser(name); s.add_argument("tag"); s.add_argument("refs", nargs="+")
    s = sub.add_parser("move"); s.add_argument("ref"); s.add_argument("--tab")
    s.add_argument("--before"); s.add_argument("--after"); s.add_argument("--top", action="store_true")
    s = sub.add_parser("tab-add"); s.add_argument("name"); s.add_argument("--app-only", action="store_true")
    s = sub.add_parser("tab-rename"); s.add_argument("tab"); s.add_argument("name")
    s = sub.add_parser("tab-delete"); s.add_argument("tab")
    for name in ("tab-hide", "tab-show"):
        s = sub.add_parser(name); s.add_argument("tab")
    sub.add_parser("graveyard-clear")
    s = sub.add_parser("apply"); s.add_argument("json", help="JSON list of operations ('-' = stdin)")
    s = sub.add_parser("migrate"); s.add_argument("src", nargs="?")
    a = p.parse_args(argv)

    try:
        if a.cmd == "list":
            cmd_list(a)
        elif a.cmd == "tasks":
            cmd_tasks(a)
        elif a.cmd == "add":
            o = {"op": "add", "text": a.text, "tab": a.tab, "to": "top" if a.top else "bottom"}
            one_op(o)
        elif a.cmd == "edit":
            one_op({"op": "edit", "id": find_note(read(), a.ref)["id"], "text": a.text})
        elif a.cmd in ("done", "undone", "delete", "block", "unblock"):
            data = read()
            ids = [find_note(data, r)["id"] for r in a.refs]
            if a.cmd in ("block", "unblock"):
                ops = [{"op": "block", "id": i, "blocked": a.cmd == "block"} for i in ids]
            else:
                ops = [{"op": "delete" if a.cmd == "delete" else "done", "id": i,
                        "done": a.cmd == "done"} for i in ids]
            errs = apply_ops(ops)
            if errs:
                sys.exit("notes-ctl: " + "; ".join(errs))
            print(f"{a.cmd}: " + ", ".join(ids))
        elif a.cmd in TAG_SHORTCUTS or a.cmd in ("tag", "untag"):
            tag, on = TAG_SHORTCUTS[a.cmd] if a.cmd in TAG_SHORTCUTS else (a.tag, a.cmd == "tag")
            data = read()
            ids = [find_note(data, r)["id"] for r in a.refs]
            errs = apply_ops([{"op": "tag", "id": i, "tag": tag, "on": on} for i in ids])
            if errs:
                sys.exit("notes-ctl: " + "; ".join(errs))
            print(f"{a.cmd}: " + ", ".join(ids))
        elif a.cmd == "move":
            data = read()
            o = {"op": "move", "id": find_note(data, a.ref)["id"]}
            if a.tab is not None:
                o["tab"] = a.tab
            if a.before:
                o["before"] = find_note(data, a.before)["id"]
            if a.after:
                o["after"] = find_note(data, a.after)["id"]
            if a.top:
                o["to"] = "top"
            one_op(o)
        elif a.cmd == "tab-add":
            one_op({"op": "tab_add", "name": a.name, "appOnly": a.app_only})
        elif a.cmd == "tab-rename":
            one_op({"op": "tab_rename", "id": a.tab, "name": a.name})
        elif a.cmd in ("tab-hide", "tab-show"):
            one_op({"op": "tab_hide", "id": find_tab(read(), a.tab), "hidden": a.cmd == "tab-hide"})
        elif a.cmd == "tab-delete":
            one_op({"op": "tab_delete", "id": a.tab})
        elif a.cmd == "graveyard-clear":
            one_op({"op": "clear_graveyard"})
        elif a.cmd == "apply":
            raw = sys.stdin.read() if a.json == "-" else a.json
            errs = apply_ops(json.loads(raw))
            for e in errs:
                print("notes-ctl:", e, file=sys.stderr)
            return 1 if errs else 0
        elif a.cmd == "migrate":
            open_n, done_n, plain = migrate(a.src)
            print(f"imported: {open_n} open tasks, {done_n} ticked (graveyard), {plain} plain notes")
    except NotesError as e:
        sys.exit(f"notes-ctl: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
