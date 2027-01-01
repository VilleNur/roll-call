#!/usr/bin/env python3
"""Roll Call's helper: asks each source for updates, and remembers the answers.

It runs when the widget asks and then ends. Nothing stays in the background.

  show                      what is known now; no network
  check [--notify]          ask every source; --notify tells about new updates
  skip ID VERSION           hide this version; a newer one shows again
  pause ID DAYS             say nothing about this app for some days
  resume ID                 end a skip or a pause
  history                   what was updated, newest first
  terminal update ID...     install in a terminal window
  terminal back ID [VERSION]
                            put an earlier version back, in a terminal window
  open-upkeep               open Upkeep's window
  restart-plasma            restart Plasma, so that updated widgets are used
  try [ID]                  say in words what your own checks give; installs nothing

For other programs, such as a key on a Stream Deck:
  waiting                   the updates to show, in the form of `upkeep status --json`; no network
  open                      open the widget in a window of its own
"""
import fcntl
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

HOME = Path.home()
STATE = Path(os.environ.get("ROLLCALL_STATE") or Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "rollcall")
CONFIG = Path(os.environ.get("ROLLCALL_CONFIG") or Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "rollcall/sources.json")
PACMAN_LOG = Path(os.environ.get("ROLLCALL_PACMAN_LOG") or "/var/log/pacman.log")
UPKEEP_APP = HOME / ".local/share/dev.afk.upkeep/stable"
UPKEEP_RELEASE = os.environ.get("ROLLCALL_UPKEEP_RELEASE") or "https://api.github.com/repos/lcestou/upkeep/releases/latest"
ONLINE = os.environ.get("ROLLCALL_ONLINE") or "api.github.com:443"
NOTES_MAX = 6000
WINDOW_WAIT = 15  # seconds for a terminal window to open
HISTORY_DAYS = 120
UPKEEP = "upkeep:"
WIDGET = "io.github.villenur.rollcall"
SELF = "self:upkeep"

os.environ["PATH"] = f"{HOME}/.local/bin:" + os.environ.get("PATH", "/usr/bin:/bin")


# ---- what is remembered ----

def empty():
    return {"checked": 0, "offline": False, "errors": [], "rows": [], "skip": {}, "pause": {}, "notified": {}, "widgets": {}}


def load():
    try:
        d = json.loads((STATE / "state.json").read_text())
        return {**empty(), **d} if isinstance(d, dict) else empty()
    except (OSError, ValueError):
        return empty()


def save(d):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"state.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(d, ensure_ascii=False))
    tmp.replace(STATE / "state.json")


class Lock:
    """Held while the state is read, changed and saved. `wait=False` gives None when somebody has it."""
    def __init__(self, name):
        STATE.mkdir(parents=True, exist_ok=True)
        self.file = open(STATE / name, "w")

    def take(self, wait=True):
        try:
            fcntl.flock(self.file, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            return True
        except BlockingIOError:
            return False

    def __enter__(self):
        self.take()
        return self

    def __exit__(self, *_):
        self.file.close()


def change(fn):
    with Lock("lock"):
        d = load()
        fn(d)
        save(d)
    return d


# ---- asking ----

def run(argv, timeout, env=None):
    """Exit code, output and error text. A program that is missing or too slow is an error, not a crash."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})})
        return p.returncode, p.stdout, p.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"no answer in {timeout} seconds"
    except OSError as e:
        return 127, "", e.strerror or str(e)


def online():
    host, _, port = ONLINE.rpartition(":")
    try:
        socket.create_connection((host, int(port)), timeout=5).close()
        return True
    except (OSError, ValueError):
        return False


def tidy(text):
    """Release notes as plain text that is pleasant to read: no pictures, no HTML, no link addresses."""
    t = str(text or "").replace("\r", "")
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"</?[a-zA-Z][^>]*>", "", t)
    t = re.sub(r"^#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"^(\s*)[*+-]\s+", r"\1• ", t, flags=re.M)
    t = re.sub(r"\*\*|__|`", "", t)
    t = "".join(c for c in t if c in "\n\t" or c.isprintable())
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t if len(t) <= NOTES_MAX else t[:NOTES_MAX].rstrip() + " …"


def web(url):
    return url if isinstance(url, str) and re.match(r"https://[^\s\"'<>]+$", url) else ""


def one_line(text, most=300):
    return " ".join(str(text or "").split())[:most]


def json_lines(text):
    for line in text.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


def upkeep_row(a):
    status = a.get("status")
    state = {"ready": "ready", "manual": "manual", "held": "held", "problem": "failing", "missing": "failing",
             "failed": "failing", "rolled_back": "failing"}.get(status, "fresh")
    return {
        "id": UPKEEP + a["key"], "name": one_line(a.get("name") or a["key"], 80), "by": "upkeep",
        "installed": a.get("installed") or "", "latest": a.get("latest") or "", "status": state,
        "detail": one_line(a.get("detail") or a.get("note") if state != "fresh" else ""), "notes": tidy(a.get("notes")),
        "url": web(a.get("releaseUrl")), "published": a.get("publishedAt") or "", "size": a.get("size") or 0,
        "running": bool(a.get("running")), "back": [p["version"] for p in a.get("restorePoints") or [] if p.get("version")],
    }


def ask_upkeep():
    """Every app Upkeep looks after. None when there is no upkeep command."""
    if not shutil.which("upkeep"):
        return None, []
    code, out, err = run(["upkeep", "check", "--json"], 180)
    rows = [upkeep_row(a) for a in json_lines(out) if a.get("key") and a.get("status") and a.get("installed") is not None]
    if not rows and code:
        raise RuntimeError(one_line(err or out) or f"stopped with code {code}")
    return rows, [one_line(d["problem"]) for d in json_lines(out) if d.get("problem")]


def numbers(version):
    return [int(n) for n in re.findall(r"\d+", version)]


def ask_upkeep_itself():
    """Upkeep updates itself only while its window or tray icon runs, so a newer one is worth telling about."""
    code, out, _ = run(["upkeep", "status", "--json"], 30)
    have = next((d.get("version") for d in json_lines(out)), None)
    if not have:
        return []
    req = urllib.request.Request(UPKEEP_RELEASE, headers={"User-Agent": "rollcall", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)
    new = str(d.get("tag_name") or "").removeprefix("v")
    if not numbers(new):
        raise RuntimeError("its newest version could not be read")
    return [{"id": SELF, "name": "Upkeep", "by": "self", "installed": have, "latest": new,
             "status": "ready" if numbers(new) > numbers(have) else "fresh",
             "detail": "Updates itself in its own window. Quit it there afterwards, or it stays in the tray.",
             "notes": tidy(d.get("body")), "url": web(d.get("html_url")), "published": d.get("published_at") or "",
             "size": 0, "running": False, "back": []}]


def sources():
    """Own checks from sources.json. Each command is a list, so no shell reads it."""
    try:
        d = json.loads(CONFIG.read_text())
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        raise RuntimeError(f"{CONFIG.name} could not be read: {one_line(e)}") from None
    apps = d.get("apps") if isinstance(d, dict) else None
    if not isinstance(apps, list):
        raise RuntimeError(f'{CONFIG.name} needs a list called "apps"')
    good = []
    for n, s in enumerate(apps, 1):
        name = s.get("id") if isinstance(s, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9-]+", name):
            raise RuntimeError(f"{CONFIG.name}: app {n} needs an id of small letters, numbers and -")
        if name in (g["id"] for g in good):
            raise RuntimeError(f"{CONFIG.name}: two apps have the id {name}")
        if bool(command(s, "check")) == bool(folder(s)):
            raise RuntimeError(f'{CONFIG.name}: {name} needs either "check", a list of words, or "git", a folder')
        good.append(s)
    return good


def command(source, what):
    c = source.get(what)
    if not (isinstance(c, list) and c and all(isinstance(x, str) for x in c)):
        return None
    return [os.path.expanduser(x) for x in c]


def folder(s):
    return os.path.expanduser(s["git"]) if isinstance(s.get("git"), str) and s["git"] else ""


def git(s, *args, timeout=30):
    """Never asks for a password: a window for it would come up at every check."""
    quiet = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS_REQUIRE": "never", "LC_ALL": "C"}
    code, out, err = run(["git", "-C", folder(s), *args], timeout, quiet)
    return code, out.strip(), err


def check_git(s):
    """A cloned folder, compared with the branch it follows. Answers as an own check does."""
    if not os.path.isdir(folder(s)):
        return 1, "", f"The folder {s['git']} was not found."
    code, _, err = git(s, "rev-parse", "--git-dir")
    if code:
        return 1, "", f"{s['git']} is not a Git folder." if "not a git repository" in err else f"Git: {err}"
    if git(s, "rev-parse", "--verify", "-q", "@{upstream}")[0]:
        return 1, "", f"{s['git']} is not on a branch that follows one on a server."
    code, _, err = git(s, "fetch", "-q", timeout=120)
    if code:
        return 1, "", err or "Git could not reach the server."
    code, out, err = git(s, "rev-list", "--left-right", "--count", "HEAD...@{upstream}")
    names = [git(s, "describe", "--tags", "--always", c)[1] for c in ("HEAD", "@{upstream}")]
    if code or not all(names):
        return 1, "", err or "Git gave no version."
    own, new = map(int, out.split())
    if own and new:
        return 1, "", f"{s['git']} has commits that its server doesn't have, so it can't be updated from here."
    return (10, " -> ".join(names), "") if new else (0, names[0], "")


def run_check(s):
    return check_git(s) if folder(s) else run(command(s, "check"), 180)


def ask_own(s):
    return own_row(s, *run_check(s))


def own_row(s, code, out, err):
    """Exit code 10 and "old -> new" mean an update, 0 means none. Anything else is a failed check."""
    last = one_line(out.strip().splitlines()[-1] if out.strip() else "")
    row = {"id": "own:" + s["id"], "name": one_line(s.get("name") or s["id"], 80), "by": "own", "installed": "", "latest": "",
           "status": "fresh", "detail": "", "notes": "", "url": web(s.get("url")), "published": "", "size": 0, "running": False,
           "back": []}
    if code == 10 and " -> " in last:
        row["installed"], row["latest"] = (x.strip() for x in last.split(" -> ", 1))
        row["status"] = "ready" if command(s, "update") else "manual"
        row["detail"] = one_line(s.get("note"))
        if command(s, "notes"):
            row["notes"] = tidy(run(command(s, "notes"), 30, {"OLD": row["installed"], "NEW": row["latest"]})[1])
        elif folder(s):
            row["notes"] = tidy(git(s, "log", "--format=- %s", "HEAD..@{upstream}")[1])
    elif code == 0:
        first = last.split(" ")[0]
        row["installed"] = row["latest"] = first if folder(s) or re.search(r"\d", first) else ""
    else:
        row["status"] = "failing"
        row["detail"] = 'The check ended with code 10, but its last line isn\'t "old -> new".' if code == 10 else \
            one_line(err.splitlines()[-1] if err else last) or f"The check stopped with code {code}."
    if command(s, "back") and ("previous" not in s or Path(os.path.expanduser(str(s["previous"]))).exists()):
        row["back"] = [""]
    return row


def try_out(name=""):
    """Says in words what own checks give now. It installs nothing, and the widget's list stays as it is."""
    found = [s for s in sources() if name in ("", s["id"])]
    if not found:
        print(f"{CONFIG} has no app with the id {name}." if name else f"There are no own checks in {CONFIG}.")
        return 1
    bad = 0
    for s in found:
        code, out, err = run_check(s)
        row = own_row(s, code, out, err)
        line = lambda label, text: print(f"  {label + ':':<12}{text}")
        print(f"\n{row['name']} ({s['id']})")
        line("Git folder", s["git"]) if folder(s) else line("Check", f"{shlex.join(command(s, 'check'))}, ended with code {code}")
        if row["status"] == "failing":
            bad = 1
            line("Result", "the check failed: " + row["detail"])
            if not folder(s):
                line("It needs", 'code 10 and the last line "old -> new" for an update, or code 0 and the version for none')
        elif row["status"] == "fresh":
            line("Result", "up to date, " + (row["installed"] or "but the last line doesn't begin with a version, so none is shown"))
        else:
            line("Result", f"an update is waiting, {row['installed']} -> {row['latest']}")
        for what in ("update", "back", "notes"):
            argv = command(s, what)
            if argv:
                there = shutil.which(os.path.join(folder(s), argv[0]) if "/" in argv[0] else argv[0])
                bad |= not there
                line(what.capitalize(), shlex.join(argv) + ("" if there else f"   ({argv[0]} was not found, or can't be run)"))
            elif what in s:
                bad = 1
                line(what.capitalize(), 'not used: it must be a list of words, such as ["my-app", "update"]')
            elif what == "update":
                line("Update", "none, so it is listed as updated by hand")
        if row["notes"]:
            line("What's new", "")
            print("\n".join("    " + t for t in row["notes"].splitlines()[:12]))
    return int(bad)


def check(notify=False):
    busy = Lock("check.lock")
    if not busy.take(wait=False):  # another panel's check: wait for its answer
        busy.take()
        busy.file.close()
        return load()
    try:
        return check_now(notify)
    finally:
        busy.file.close()


def check_now(notify):
    if not online():  # not asked at all: Upkeep would note every app as failed
        return change(lambda d: d.update(offline=True))
    got, errors = {}, []

    def ask(name, fn):
        try:
            got[name] = fn()
        except Exception as e:  # one broken source must not hide the others
            errors.append({"name": name, "why": one_line(e) or type(e).__name__})

    own = []
    try:
        own = sources()
    except RuntimeError as e:
        errors.append({"name": "Own checks", "why": str(e)})
    jobs = [threading.Thread(target=ask, args=("Upkeep", ask_upkeep))]
    if shutil.which("upkeep"):
        jobs.append(threading.Thread(target=ask, args=("Upkeep's own version", ask_upkeep_itself)))
    jobs += [threading.Thread(target=ask, args=("own:" + s["id"], lambda s=s: ask_own(s))) for s in own]
    for j in jobs:
        j.start()
    for j in jobs:
        j.join()

    failed = {e["name"] for e in errors}
    fresh = []

    def merge(d):
        nonlocal fresh
        rows, problems = got.get("Upkeep") or (None, [])
        errors.extend({"name": "Upkeep's app list", "why": p} for p in problems)
        old = d["rows"]
        new = [r for r in old if r["by"] == "upkeep"] if "Upkeep" in failed else list(rows or [])
        new += [r for r in old if r["by"] == "self"] if "Upkeep's own version" in failed else got.get("Upkeep's own version") or []
        new += [r for r in old if r["by"] == "own"] if "Own checks" in failed else [got["own:" + s["id"]] for s in own if "own:" + s["id"] in got]
        # A check that fails now keeps what was known: an update found yesterday is still there.
        before = {r["id"]: r for r in old}
        for r in new:
            b = before.get(r["id"])
            if r["status"] == "failing" and r["by"] == "own" and b and b["status"] == "ready":
                r.update({k: b[k] for k in ("installed", "latest", "notes", "status")}, detail="The latest check failed: " + r["detail"])
        d.update(rows=new, errors=errors, offline=False, checked=int(time.time()))
        forget(d)
        fresh = [r for r in view(d)["rows"] if r["state"] == "waiting" and d["notified"].get(r["id"]) != r["latest"]]
        d["notified"] = {r["id"]: r["latest"] for r in d["rows"] if r["status"] in ("ready", "manual")}

    d = change(merge)
    if notify and fresh:
        tell(fresh)
    return d


def forget(d):
    """Skips of older versions, ended pauses, and both for apps that are gone."""
    now, rows = time.time(), {r["id"]: r for r in d["rows"]}
    d["skip"] = {i: v for i, v in d["skip"].items() if i in rows and rows[i]["latest"] == v and rows[i]["status"] != "fresh"}
    d["pause"] = {i: t for i, t in d["pause"].items() if i in rows and t > now}


def tell(rows):
    names = [f"{r['name']} {r['latest']}".strip() for r in rows]
    body = "\n".join(names[:5] + ([f"and {len(names) - 5} more"] if len(names) > 5 else []))
    body = body.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    title = "1 update is waiting" if len(names) == 1 else f"{len(names)} updates are waiting"
    run(["notify-send", "-a", "Roll Call", "-i", "system-software-update", "--", title, body], 10)


# ---- showing ----

def view(d):
    """Each row with the state it is shown in. The only place that decides it."""
    now = time.time()
    for r in d["rows"]:
        until = d["pause"].get(r["id"], 0)
        if r["status"] == "fresh":
            r["state"] = "fresh"
        elif until > now:
            r["state"], r["until"] = "paused", until
        elif r["status"] == "held":
            r["state"] = "held"
        elif r["status"] == "failing":
            r["state"] = "failing"
        elif d["skip"].get(r["id"]) == r["latest"]:
            r["state"] = "skipped"
        else:
            r["state"] = "waiting"
    return d


def show():
    """The saved answers, put right with what Upkeep has saved since. About 0.1 s, no network."""
    d = load()
    if any(r["by"] == "upkeep" for r in d["rows"]) and shutil.which("upkeep"):
        s = next(json_lines(run(["upkeep", "status", "--json"], 20)[1]), None)
        if s and isinstance(s.get("counts"), dict):
            correct(d, s)
    used, auto = widgets_in_use()
    d["restart"], seen = outdated(used, d["widgets"], plasma_started())
    if seen != d["widgets"]:
        change(lambda d: d.update(widgets=seen))
    d["autoRestart"] = auto
    del d["widgets"]
    return view(d)


# ---- widgets that Plasma still runs in their old version ----

def plasma_started():
    """When the running Plasma was started, or None."""
    now = time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
    times = []
    for p in Path("/proc").glob("[0-9]*"):
        try:
            if (p / "comm").read_text() == "plasmashell\n" and p.stat().st_uid == os.getuid():
                times.append(now + int((p / "stat").read_text().rpartition(")")[2].split()[19]) / os.sysconf("SC_CLK_TCK"))
        except (OSError, ValueError, IndexError):
            continue
    return max(times, default=None)


def widgets_in_use():
    """The widgets on panels, desktops and in the tray, and whether this one is set to restart Plasma."""
    used, options, section = {}, set(), ""
    for f in Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config").glob("plasma-*-appletsrc"):
        try:
            lines = f.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if line.startswith("["):
                section = f.name + line
            elif line.startswith("plugin="):
                used[section] = line[7:]
            elif line == "restartPlasma=true":
                options.add(section.removesuffix("[Configuration][General]"))
    return set(used.values()), any(used.get(o) == WIDGET for o in options)


def outdated(used, seen, started):
    """Widgets changed since Plasma started, and for each one the file time of the version Plasma has.
    One seen for the first time was just added, so Plasma has read its newest files."""
    found, now = [], {}
    if not started:
        return found, seen
    for name in sorted(used):
        place = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "plasma/plasmoids" / name
        try:
            # The folder's own time too: going back puts a folder with old files in its place.
            at = max([place.stat().st_ctime_ns] + [os.stat(os.path.join(d, f)).st_ctime_ns for d, _, files in os.walk(place) if not d.endswith("__pycache__") for f in files])
            about = json.loads((place / "metadata.json").read_text())["KPlugin"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        now[name] = at if at / 1e9 <= started else seen.get(name, at)
        if now[name] != at:
            found.append({"name": str(about.get("Name") or name), "at": at / 1e9})
    return found, now


def restart_plasma():
    """Programs started from Plasma have groups of their own, so they stay open."""
    unit = "plasma-plasmashell.service"
    if run(["systemctl", "--user", "is-active", "--quiet", unit], 10)[0] != 0:
        print("Plasma can't be restarted from here. Log out and in to use the new version.", file=sys.stderr)
        return 1
    code, _, err = run(["systemctl", "--user", "restart", unit], 60)
    if code != 0:
        print("Plasma didn't restart: " + one_line(err), file=sys.stderr)
    return code


def waiting():
    """What the widget counts on its icon, for other programs. `checked` is 0 when it has never looked."""
    d = show()
    out = {"checked": d["checked"], "ready": [], "manual": []}
    for r in d["rows"]:
        if r["state"] == "waiting":
            out["manual" if r["status"] == "manual" else "ready"].append({k: r[k] for k in ("name", "installed", "latest")})
    return out


def correct(d, s):
    """An update done in Upkeep's own window is no longer waiting, and one it found since is."""
    now = {a.get("key"): (kind, a) for kind in ("ready", "manual", "held", "failing") for a in s.get(kind) or []}
    for r in d["rows"]:
        if r["by"] == "self" and s.get("version"):
            r["installed"] = s["version"]
            r["status"] = "ready" if numbers(r["latest"]) > numbers(s["version"]) else "fresh"
        if r["by"] != "upkeep":
            continue
        kind, a = now.get(r["id"].removeprefix(UPKEEP), (None, None))
        if kind is None:
            if r["status"] in ("ready", "manual"):
                r["installed"] = r["latest"]
            r.update(status="fresh", detail="")
            continue
        if a.get("latest") and a["latest"] != r["latest"]:
            r.update(latest=a["latest"], notes="", url="", published="")
        r.update(status=kind, installed=a.get("installed") or r["installed"])


def stamp(text):
    try:
        return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


def package_history(text, since):
    """One entry a day for system packages, from pacman's log."""
    days = {}
    for m in re.finditer(r"^\[([^\]]+)\] \[ALPM\] (upgraded|installed|removed|downgraded) (\S+) \((.*)\)$", text, re.M):
        at = stamp(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", m[1]))
        if at < since:
            continue
        day = days.setdefault(datetime.fromtimestamp(at).date(), {"at": at, "n": {}, "lines": []})
        day["at"] = max(day["at"], at)
        day["n"][m[2]] = day["n"].get(m[2], 0) + 1
        what = m[4].replace(" -> ", " → ")
        day["lines"].append(f"{m[3]} {what}" if m[2] == "upgraded" else f"{m[3]} {what} ({m[2]})")
    return [{"at": d["at"], "name": "System packages", "by": "packages", "from": "", "to": "", "result": "updated",
             "detail": ", ".join(f"{n} {'updated' if k == 'upgraded' else k}" for k, n in d["n"].items()),
             "lines": sorted(d["lines"])} for d in days.values()]


def history():
    since, out = time.time() - HISTORY_DAYS * 86400, []
    if shutil.which("upkeep"):
        for a in json_lines(run(["upkeep", "history", "--json"], 20)[1]):
            at = stamp(a.get("at"))
            if at >= since and a.get("name") and a.get("result") != "cleaned":
                out.append({"at": at, "name": one_line(a["name"], 80), "by": "upkeep", "from": a.get("from") or "", "to": a.get("to") or "",
                            "result": a.get("result") or "", "detail": one_line(a.get("detail")), "lines": []})
    try:
        out += [a for a in json_lines((STATE / "history.jsonl").read_text()) if a.get("at", 0) >= since]
    except OSError:
        pass
    try:
        with open(PACMAN_LOG, "rb") as f:  # the end is enough, however old the log is
            f.seek(max(0, os.fstat(f.fileno()).st_size - 3_000_000))
            out += package_history(f.read().decode(errors="replace"), since)
    except OSError:
        pass
    return sorted(out, key=lambda a: -a["at"])


# ---- doing, in a terminal window ----

def remember(row, before, after, result, detail=""):
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "history.jsonl", "a") as f:
        f.write(json.dumps({"at": int(time.time()), "name": row["name"], "by": "own", "from": before, "to": after, "result": result,
                            "detail": detail, "lines": []}, ensure_ascii=False) + "\n")


def own_source(row_id):
    return next((s for s in sources() if "own:" + s["id"] == row_id), None)


def do_own(row, what):
    """Runs an own command, asks its check again, and notes the change."""
    s = own_source(row["id"])
    argv = s and command(s, what)
    if not argv:
        print(f"{row['name']} has no command for this in {CONFIG}.")
        return 1
    old = ""
    if folder(s) and what == "update":
        old = git(s, "rev-parse", "HEAD")[1]
        code = subprocess.run(["git", "-C", folder(s), "merge", "--ff-only", "-q", "@{upstream}"]).returncode
    try:
        # ROLLCALL tells the command that the widget takes care of restarting Plasma.
        code = code if old and code else subprocess.run(argv, cwd=folder(s) or None, env={**os.environ, "ROLLCALL": "1"}).returncode
    except OSError as e:
        print(f"Could not start {argv[0]}: {e.strerror}")
        code = 1
    if old and code:  # not installed, so the folder must not say that it is; changes of one's own stay
        git(s, "reset", "-q", "--keep", old)
    new = ask_own(s)
    before, after = row["installed"], new["installed"]
    if code:
        remember(row, before, row["latest"] if what == "update" else "", "failed", f"stopped with code {code}")
    elif after and after != before:
        remember(row, before, after, "updated" if what == "update" else "restored")
    change(lambda d: d.update(rows=[new if r["id"] == row["id"] else r for r in d["rows"]]))
    return code


def update(ids):
    rows = {r["id"]: r for r in show()["rows"]}
    todo = [rows[i] for i in ids if i in rows and rows[i]["status"] == "ready"]
    if not todo:
        print("Nothing to update: it may be up to date already.")
        return 0
    code, keys = 0, [r["id"].removeprefix(UPKEEP) for r in todo if r["by"] == "upkeep"]
    if keys:
        code |= subprocess.run(["upkeep", "install", *keys]).returncode
        result = ask_upkeep()[0] or []
        change(lambda d: d.update(rows=result + [r for r in d["rows"] if r["by"] != "upkeep"]))
    for r in todo:
        if r["by"] == "own":
            print(f"\n{r['name']}")
            code |= do_own(r, "update")
        elif r["by"] == "self":
            print("\nOpening Upkeep, which updates itself in its own window.")
            open_upkeep()
    return code


def back(row_id, version=""):
    row = next((r for r in show()["rows"] if r["id"] == row_id), None)
    if not row or not row["back"]:
        print("There is no earlier version to put back.")
        return 1
    if row["by"] == "own":  # its own command asks
        return do_own(row, "back")
    version = version or row["back"][0]
    if version not in row["back"]:
        print(f"{row['name']} {version} is not kept any more.")
        return 1
    if input(f"Put {row['name']} {version} back in place of {row['installed']}? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Nothing was changed.")
        return 0
    code = subprocess.run(["upkeep", "restore", row_id.removeprefix(UPKEEP), version]).returncode
    result = ask_upkeep()[0] or []
    change(lambda d: d.update(rows=result + [r for r in d["rows"] if r["by"] != "upkeep"]))
    return code


def open_upkeep():
    start = UPKEEP_APP / "upkeep-start.sh"
    if not start.exists():
        print("Upkeep's window was not found.", file=sys.stderr)
        return 1
    subprocess.Popen(apart(["sh", str(start), str(UPKEEP_APP)]), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def open_window():
    if not shutil.which("plasmawindowed"):
        print("plasmawindowed was not found. It is part of Plasma (plasma-workspace).", file=sys.stderr)
        return 1
    subprocess.Popen(apart(["plasmawindowed", WIDGET]), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def apart(argv):
    """In a group of its own, so that a restart of Plasma doesn't end it half way."""
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--", *argv] if shutil.which("systemd-run") else argv


# What comes before the command. Most terminals take -e. The options for Ghostty and Konsole give the window a copy of its own.
TERMINALS = {"ghostty": ["--gtk-single-instance=false", "-e"], "konsole": ["--separate", "-e"], "gnome-terminal": ["--"],
             "ptyxis": ["--"], "xfce4-terminal": ["-x"], "wezterm": ["start", "--"]}


def default_terminal():
    """The terminal chosen in Plasma's settings (Default Applications). Plasma saves nothing when it is Konsole."""
    section = ""
    try:
        lines = (Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "kdeglobals").read_text(errors="replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        if line.startswith("["):
            section = line
        elif section == "[General]" and line.startswith("TerminalApplication="):
            try:
                argv = shlex.split(line.partition("=")[2])
            except ValueError:
                break
            if argv and shutil.which(argv[0]):
                return argv
    return ["konsole"] if shutil.which("konsole") else None


def terminal(args):
    """Opens the window, and ends when it is closed."""
    STATE.mkdir(parents=True, exist_ok=True)
    for old in STATE.glob("window.*"):  # left by a helper that was ended, such as by a restart of Plasma
        if not os.path.exists("/proc/" + old.name.removeprefix("window.")):
            old.unlink(missing_ok=True)
    mark = STATE / f"window.{os.getpid()}"
    inner = [sys.executable, "-I", os.path.abspath(__file__), "in-terminal", mark.name, *args]
    chosen = default_terminal()
    if chosen:
        before = TERMINALS.get(os.path.basename(chosen[0]), ["-e"])
        argv = [*chosen, *(a for a in before if a != "start" or a not in chosen), *inner]  # WezTerm's setting may have it already
    elif shutil.which("xdg-terminal-exec"):
        argv = ["xdg-terminal-exec", *inner]
    else:
        print("No terminal window was found. Install Konsole or xdg-terminal-exec.", file=sys.stderr)
        return 1
    try:
        mark.write_text("")
        code = subprocess.run(apart(argv), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        if was_open(mark, WINDOW_WAIT if code == 0 else 0):
            return 0
    except OSError:
        pass
    finally:
        mark.unlink(missing_ok=True)
    print(f"{os.path.basename(argv[0])} didn't open a window for this. You can choose another terminal in System Settings > Default Applications.", file=sys.stderr)
    return 1


def was_open(mark, seconds):
    """Waits until the window is closed. Some terminals give it to a copy that is already running, and end at once."""
    until = time.monotonic() + seconds
    while not mark.read_text():
        if time.monotonic() >= until:
            return False
        time.sleep(0.1)
    with open(mark) as f:
        fcntl.flock(f, fcntl.LOCK_EX)
    return True


def in_terminal(mark, args):
    try:
        held = open(STATE / os.path.basename(mark), "r+")  # locked for as long as this runs
        fcntl.flock(held, fcntl.LOCK_EX)
        held.write("open")
        held.flush()
    except OSError:
        pass
    try:
        code = update(args[1:]) if args[0] == "update" else back(*args[1:3])
    except KeyboardInterrupt:
        code = 130
    except Exception as e:
        print(f"\nIt stopped: {one_line(e)}")
        code = 1
    try:
        input("\n" + ("Done." if code == 0 else "Not everything worked: see above.") + " Press Enter to close. ")
    except (EOFError, KeyboardInterrupt):
        pass
    return code


def main(argv):
    what, args = (argv[0], argv[1:]) if argv else ("", [])
    if what == "show":
        out = show()
    elif what == "check":
        check("--notify" in args)
        out = show()
    elif what == "skip" and len(args) == 2:
        change(lambda d: d["skip"].update({args[0]: args[1]}))
        out = show()
    elif what == "pause" and len(args) == 2 and args[1].isdigit() and 1 <= int(args[1]) <= 365:
        change(lambda d: d["pause"].update({args[0]: int(time.time()) + int(args[1]) * 86400}))
        out = show()
    elif what == "resume" and len(args) == 1:
        change(lambda d: (d["skip"].pop(args[0], None), d["pause"].pop(args[0], None)))
        out = show()
    elif what == "history":
        out = history()
    elif what == "terminal" and args and args[0] in ("update", "back"):
        return terminal(args)
    elif what == "in-terminal" and len(args) >= 3 and args[1] in ("update", "back"):
        return in_terminal(args[0], args[1:])
    elif what == "open-upkeep":
        return open_upkeep()
    elif what == "restart-plasma":
        return restart_plasma()
    elif what == "try" and len(args) < 2:
        try:
            return try_out(*args)
        except RuntimeError as e:
            print(e)
            return 1
    elif what == "waiting":
        out = waiting()
    elif what == "open":
        return open_window()
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
