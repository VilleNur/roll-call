#!/usr/bin/env python3
"""Tests of updates.py with made-up programs in a made-up home folder. Nothing real is asked or changed."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

CODE = Path(__file__).resolve().parent.parent / "io.github.villenur.rollcall/contents/code/updates.py"


def app(key, installed, latest, status, **more):
    return {"key": key, "name": key.title(), "installed": installed, "latest": latest, "status": status, "restorePoints": [], **more}


class Release(BaseHTTPRequestHandler):
    tag = "v0.2.0"

    def do_GET(self):
        body = json.dumps({"tag_name": self.tag, "body": "Less power", "html_url": "https://example.org/r"}).encode()
        self.send_response(200 if self.tag else 500)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.bin = self.home / ".local/bin"
        self.bin.mkdir(parents=True)
        self.server = HTTPServer(("127.0.0.1", 0), Release)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        Release.tag = "v0.2.0"
        at = f"127.0.0.1:{self.server.server_port}"
        env = {"HOME": str(self.home), "PATH": f"{self.home}/none:/usr/bin:/bin", "ROLLCALL_STATE": str(self.home / "state"),
               "ROLLCALL_CONFIG": str(self.home / "sources.json"),
               "ROLLCALL_PACMAN_LOG": str(self.home / "pacman.log"), "ROLLCALL_UPKEEP_RELEASE": f"http://{at}/", "ROLLCALL_ONLINE": at}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):  # set on some computers, also GitHub's
            os.environ.pop(k, None)
        spec = importlib.util.spec_from_file_location("updates", CODE)
        self.u = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.u)
        self.u.WINDOW_WAIT = 0.3
        self.program("notify-send", f'printf "%s\\n" "$@" >> {self.home}/notes')

    def program(self, name, body):
        f = self.bin / name
        f.write_text("#!/bin/sh\n" + body + "\n")
        f.chmod(0o755)

    def upkeep(self, apps, version="0.1.0", code=0):
        (self.home / "check").write_text("\n".join(json.dumps(a) for a in apps))
        lists = {k: [] for k in ("ready", "manual", "held", "failing")}
        for a in apps:
            k = {"problem": "failing"}.get(a["status"], a["status"])
            if k in lists:
                lists[k].append({k2: a[k2] for k2 in ("key", "name", "installed", "latest")})
        (self.home / "status").write_text(json.dumps({"version": version, "counts": {}, **lists}))
        self.program("upkeep", f'echo "$@" >> {self.home}/asked\n[ "$1" = check ] && {{ cat {self.home}/check; exit {code}; }}\n'
                               f'[ "$1" = status ] && cat {self.home}/status\n[ "$1" = history ] && cat {self.home}/history 2>/dev/null\nexit 0')

    def own(self, **more):
        (self.home / "sources.json").write_text(json.dumps({"apps": [{"id": "bar", "name": "Task bar", "check": ["bar", "check"], **more}]}))

    def quietly(self, fn, *a):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = fn(*a)
        return code, out.getvalue()

    def states(self, d=None):
        return {r["id"]: r["state"] for r in (d or self.u.show())["rows"]}

    def notes(self):
        f = self.home / "notes"
        return f.read_text() if f.exists() else ""


class Checking(Base):
    def test_all_sources(self):
        self.upkeep([app("one", "1", "2", "ready", notes="# New\n* a **b** [c](https://x.y)", releaseUrl="https://example.org"),
                     app("two", "1", "1", "fresh"), app("bad", "1", "3", "problem", detail="No file matches"), app("gone", None, "1", "fresh")])
        self.program("bar", 'echo "5 -> 6"; exit 10')
        self.own(update=["bar", "update"], notes=["sh", "-c", "echo $OLD to $NEW"])
        self.u.check()
        d = self.u.show()
        self.assertEqual(self.states(d), {"upkeep:one": "waiting", "upkeep:two": "fresh", "upkeep:bad": "failing", "self:upkeep": "waiting", "own:bar": "waiting"})
        rows = {r["id"]: r for r in d["rows"]}
        self.assertEqual(rows["upkeep:one"]["notes"], "New\n• a b c")
        self.assertEqual((rows["own:bar"]["installed"], rows["own:bar"]["latest"], rows["own:bar"]["notes"]), ("5", "6", "5 to 6"))
        self.assertEqual(d["errors"], [])

    def test_nothing_installed(self):
        self.u.check()
        d = self.u.show()
        self.assertEqual((d["rows"], d["errors"]), ([], []))
        self.assertGreater(d["checked"], 0)

    def test_no_network_asks_nobody_and_keeps_the_list(self):
        self.upkeep([app("one", "1", "2", "ready")])
        self.u.check()
        before = self.u.load()["checked"]
        (self.home / "asked").unlink()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.u.ONLINE = f"127.0.0.1:{s.getsockname()[1]}"
            self.u.check()
        d = self.u.load()
        self.assertTrue(d["offline"])
        self.assertEqual((d["checked"], len(d["rows"])), (before, 2))
        self.assertFalse((self.home / "asked").exists())

    def test_a_broken_source_keeps_its_old_answers(self):
        self.upkeep([app("one", "1", "2", "ready")])
        self.program("bar", 'echo "5 -> 6"; exit 10')
        self.own(update=["bar", "update"])
        self.u.check()
        self.program("upkeep", "echo broken >&2; exit 1")
        self.program("bar", "echo 'server is down' >&2; exit 3")
        self.u.check()
        d = self.u.show()
        self.assertEqual((self.states(d)["upkeep:one"], self.states(d)["own:bar"]), ("waiting", "waiting"))
        self.assertIn({"name": "Upkeep", "why": "broken"}, d["errors"])
        self.assertIn("server is down", [r for r in d["rows"] if r["id"] == "own:bar"][0]["detail"])

    def test_a_failed_first_check_says_why(self):
        self.own()
        self.program("bar", "echo 'server is down' >&2; exit 3")
        self.u.check()
        r = self.u.show()["rows"][0]
        self.assertEqual((r["state"], r["detail"]), ("failing", "server is down"))

    def test_bad_sources_file(self):
        for text in ("{", '{"apps":[{"id":"A b","check":["x"]}]}', '{"apps":[{"id":"a","check":"rm x"}]}'):
            (self.home / "sources.json").write_text(text)
            self.u.check()
            self.assertEqual(self.u.show()["errors"][0]["name"], "Own checks")

    def test_own_version_is_by_number(self):
        for tag, state in (("v0.1.0", "fresh"), ("v0.1.10", "waiting"), ("v0.0.9", "fresh")):
            Release.tag = tag
            self.upkeep([], version="0.1.0")
            self.u.check()
            self.assertEqual(self.states()["self:upkeep"], state, tag)

    def test_damaged_state_starts_again(self):
        (self.home / "state").mkdir()
        (self.home / "state/state.json").write_text("{ not json")
        self.assertEqual(self.u.show()["rows"], [])

    def test_two_checks_at_once_ask_once(self):
        self.upkeep([app("one", "1", "2", "ready")])
        self.program("upkeep", (self.bin / "upkeep").read_text().split("\n", 1)[1].replace("check ] &&", "check ] && sleep 0.5 &&", 1))
        ts = [threading.Thread(target=self.u.check) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual((self.home / "asked").read_text().splitlines().count("check --json"), 1)


class Choosing(Base):
    def setUp(self):
        super().setUp()
        Release.tag = "v0.1.0"

    def test_skip_lasts_until_the_next_version(self):
        self.upkeep([app("one", "1", "2", "ready")])
        self.u.check()
        self.u.change(lambda d: d["skip"].update({"upkeep:one": "2"}))
        self.u.check()
        self.assertEqual(self.states()["upkeep:one"], "skipped")
        self.upkeep([app("one", "1", "3", "ready")])
        self.u.check()
        self.assertEqual(self.states()["upkeep:one"], "waiting")
        self.assertEqual(self.u.load()["skip"], {})

    def test_pause_ends_by_itself_and_covers_failures(self):
        self.upkeep([app("one", "1", "2", "problem", detail="x")])
        self.u.check()
        self.u.change(lambda d: d["pause"].update({"upkeep:one": time.time() + 99}))
        self.assertEqual(self.states()["upkeep:one"], "paused")
        self.u.change(lambda d: d["pause"].update({"upkeep:one": time.time() - 1}))
        self.assertEqual(self.states()["upkeep:one"], "failing")

    def test_waiting_for_other_programs(self):
        self.assertEqual(self.u.waiting(), {"checked": 0, "ready": [], "manual": []})
        self.upkeep([app("one", "1", "2", "ready"), app("two", "1", "3", "manual"), app("bad", "1", "3", "problem"), app("new", "1", "1", "fresh"),
                     app("three", "1", "2", "ready"), app("four", "1", "2", "ready")], version="0.2.0")
        self.program("bar", 'echo "5 -> 6"; exit 10')
        self.own()
        self.u.check()
        self.u.change(lambda d: (d["skip"].update({"upkeep:three": "2"}), d["pause"].update({"upkeep:four": int(time.time()) + 999})))
        w = self.u.waiting()
        self.assertGreater(w["checked"], 0)
        self.assertEqual([r["latest"] for r in w["ready"]], ["2"])
        self.assertEqual(sorted((r["name"], r["installed"], r["latest"]) for r in w["manual"])[0], ("Task bar", "5", "6"))
        self.assertEqual(len(w["manual"]), 2)

    def test_window_of_its_own(self):
        calls, have = [], {"plasmawindowed", "systemd-run"}
        with mock.patch.object(self.u.shutil, "which", lambda n: n if n in have else None), \
                mock.patch.object(self.u.subprocess, "Popen", lambda a, **k: calls.append(a)):
            self.assertEqual(self.u.main(["open"]), 0)
            have.clear()
            self.assertEqual(self.u.main(["open"]), 1)
        self.assertEqual(calls[0][-2:], ["plasmawindowed", "io.github.villenur.rollcall"])
        self.assertEqual(len(calls), 1)

    def test_done_in_upkeeps_window(self):
        self.upkeep([app("one", "1", "2", "ready"), app("two", "1", "1", "fresh")])
        self.u.check()
        self.upkeep([app("one", "2", "2", "fresh"), app("two", "1", "4", "ready")])
        rows = {r["id"]: r for r in self.u.show()["rows"]}
        self.assertEqual((rows["upkeep:one"]["state"], rows["upkeep:one"]["installed"]), ("fresh", "2"))
        self.assertEqual((rows["upkeep:two"]["state"], rows["upkeep:two"]["latest"]), ("waiting", "4"))

    def test_notifies_once_for_each_version(self):
        self.upkeep([app("one", "1", "2", "ready", name="One & <b>two</b>")])
        self.u.check(notify=True)
        self.assertIn("One &amp; &lt;b&gt;two", self.notes())
        self.assertIn("1 update is waiting", self.notes())
        self.u.check(notify=True)
        self.assertEqual(self.notes().count("waiting"), 1)
        self.upkeep([app("one", "1", "3", "ready")])
        self.u.check(notify=True)
        self.assertEqual(self.notes().count("waiting"), 2)

    def test_quiet_about_paused_and_seen(self):
        self.upkeep([app("one", "1", "2", "ready")])
        self.u.check()  # by hand: seen in the pop-up
        self.u.check(notify=True)
        self.u.change(lambda d: d["pause"].update({"upkeep:one": time.time() + 99}))
        self.upkeep([app("one", "1", "3", "ready")])
        self.u.check(notify=True)
        self.assertEqual(self.notes(), "")


class Doing(Base):
    def setUp(self):
        super().setUp()
        Release.tag = "v0.1.0"

    def test_update_gives_upkeep_only_what_is_ready(self):
        self.upkeep([app("one", "1", "2", "ready"), app("two", "1", "1", "fresh"), app("three", "1", "2", "ready")])
        self.u.check()
        self.quietly(self.u.update, ["upkeep:one", "upkeep:two", "upkeep:--all", "upkeep:three"])
        self.assertIn("install one three", (self.home / "asked").read_text().splitlines())

    def test_own_update_is_written_down(self):
        self.program("bar", f'[ "$1" = update ] && touch {self.home}/new && exit 0\n[ -e {self.home}/new ] && {{ echo "6 is current"; exit 0; }}\necho "5 -> 6"; exit 10')
        self.own(update=["bar", "update"])
        self.u.check()
        self.assertEqual(self.quietly(self.u.update, ["own:bar"])[0], 0)
        self.assertEqual(self.states()["own:bar"], "fresh")
        h = self.u.history()
        self.assertEqual([(a["name"], a["from"], a["to"], a["result"]) for a in h], [("Task bar", "5", "6", "updated")])

    def test_own_update_that_was_declined_or_failed(self):
        self.program("bar", '[ "$1" = update ] && exit 0\necho "5 -> 6"; exit 10')
        self.own(update=["bar", "update"])
        self.u.check()
        self.quietly(self.u.update, ["own:bar"])
        self.assertEqual((self.u.history(), self.states()["own:bar"]), ([], "waiting"))
        self.program("bar", '[ "$1" = update ] && exit 4\necho "5 -> 6"; exit 10')
        self.assertEqual(self.quietly(self.u.update, ["own:bar"])[0], 4)
        self.assertEqual(self.u.history()[0]["result"], "failed")

    def test_back_asks_first_and_takes_only_kept_versions(self):
        self.upkeep([app("one", "3", "3", "fresh", restorePoints=[{"version": "2"}])])
        self.u.check()
        with mock.patch("builtins.input", return_value="n"):
            self.quietly(self.u.back, "upkeep:one")
        self.assertEqual(self.quietly(self.u.back, "upkeep:one", "1")[0], 1)
        self.assertNotIn("restore", (self.home / "asked").read_text())
        with mock.patch("builtins.input", return_value="y"):
            self.quietly(self.u.back, "upkeep:one", "2")
        self.assertIn("restore one 2", (self.home / "asked").read_text())


class Terminal(Base):
    def opened(self, argv):
        """What a terminal does: the command in the window says that it is open."""
        if "in-terminal" in argv:
            (self.u.STATE / argv[argv.index("in-terminal") + 1]).write_text("open")
        return mock.Mock(returncode=0)

    def test_window_gets_the_command_as_a_list(self):
        calls = []
        have = {"konsole", "systemd-run"}
        with mock.patch.object(self.u.shutil, "which", lambda n: n if n in have else None), \
                mock.patch.object(self.u.subprocess, "run", lambda a, **_: calls.append(a) or self.opened(a)), \
                contextlib.redirect_stderr(io.StringIO()):
            self.u.main(["terminal", "update", "upkeep:a b", "own:$(x)"])
            have.discard("systemd-run")
            self.u.main(["terminal", "back", "own:a"])
            have.discard("konsole")
            self.assertEqual(self.u.main(["terminal", "back", "own:a"]), 1)
        self.assertEqual(calls[0][:6], ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--"])
        self.assertEqual((calls[0][-5], calls[0][-3:]), ("in-terminal", ["update", "upkeep:a b", "own:$(x)"]))
        self.assertEqual((calls[1][:3], calls[1][-2:]), (["konsole", "--separate", "-e"], ["back", "own:a"]))

    def test_an_error_stays_readable(self):
        with mock.patch.object(self.u, "update", side_effect=RuntimeError("boom")), mock.patch("builtins.input") as wait, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.u.in_terminal("window.1", ["update", "x"]), 1)
        self.assertIn("boom", out.getvalue())
        self.assertIn("Not everything worked", wait.call_args[0][0])

    def test_a_terminal_that_ends_at_once(self):
        """It gave the window to a copy that was already running. The list must not be read before that window is closed."""
        self.program("systemd-run", 'while [ "$1" != -- ]; do shift; done; shift; exec "$@"')
        self.program("konsole", 'shift 2; "$@" </dev/null >/dev/null 2>&1 &')
        self.program("bar", f'[ "$1" = update ] && sleep 0.5 && touch {self.home}/new && exit 0\n[ -e {self.home}/new ] && {{ echo 6; exit 0; }}\necho "5 -> 6"; exit 10')
        self.own(update=["bar", "update"])
        self.u.check()
        self.u.WINDOW_WAIT = 10
        (self.u.STATE / "window.99999999").touch()
        self.assertEqual(self.u.terminal(["update", "own:bar"]), 0)
        self.assertEqual(self.states()["own:bar"], "fresh")
        self.assertEqual(list(self.u.STATE.glob("window.*")), [])

    def test_no_window(self):
        self.program("systemd-run", 'while [ "$1" != -- ]; do shift; done; shift; exec "$@"')
        for code in (0, 1):
            self.program("konsole", f"exit {code}")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.u.terminal(["update", "own:bar"]), 1)
            self.assertIn("konsole didn't open a window", err.getvalue())


class Git(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{w}_{k}": "a@b.c" for w in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}})
        p.start()
        self.addCleanup(p.stop)
        self.git("init", "-q", "-b", "main", "server")
        self.commit("server", "First")
        self.git("-C", "server", "tag", "v1.0")
        self.git("clone", "-q", "server", "copy")
        self.program("put", f'echo "$ROLLCALL $(cat app)" >> {self.home}/put; [ ! -e {self.home}/broken ]')
        self.follow()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.home, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, where, text):
        (self.home / where / "app").write_text(text)
        self.git("-C", where, "add", "app")
        self.git("-C", where, "commit", "-qm", text)

    def follow(self, **more):
        (self.home / "sources.json").write_text(json.dumps({"apps": [{"id": "it", "name": "It", "git": "~/copy", "update": ["put"], **more}]}))

    def row(self):
        return next(r for r in self.u.check()["rows"] if r["id"] == "own:it")

    def test_an_update(self):
        r = self.row()
        self.assertEqual((r["status"], r["installed"]), ("fresh", "v1.0"))
        self.commit("server", "Second")
        self.commit("server", "Third")
        r = self.row()
        self.assertEqual((r["status"], r["installed"], r["notes"]), ("ready", "v1.0", "• Third\n• Second"))
        self.assertRegex(r["latest"], r"^v1\.0-2-g[0-9a-f]+$")
        self.assertEqual((self.home / "copy/app").read_text(), "First", "a check changes nothing")
        self.assertEqual(self.quietly(self.u.update, ["own:it"])[0], 0)
        self.assertEqual((self.home / "put").read_text(), "1 Third\n", "the new files, in their folder, told who started it")
        self.assertEqual((self.states()["own:it"], self.u.history()[0]["to"]), ("fresh", r["latest"]))

    def test_an_install_that_fails_is_offered_again(self):
        self.commit("server", "Second")
        (self.home / "broken").touch()
        self.row()
        self.assertEqual(self.quietly(self.u.update, ["own:it"])[0], 1)
        self.assertEqual(((self.home / "copy/app").read_text(), self.states()["own:it"]), ("First", "waiting"))
        (self.home / "broken").unlink()
        self.assertEqual(self.quietly(self.u.update, ["own:it"])[0], 0)
        self.assertEqual(self.states()["own:it"], "fresh")

    def test_changes_of_ones_own_stay(self):
        self.commit("server", "Second")
        (self.home / "copy/app").write_text("Mine")
        self.row()
        self.assertNotEqual(self.quietly(self.u.update, ["own:it"])[0], 0)
        self.assertEqual((self.home / "copy/app").read_text(), "Mine")
        self.assertFalse((self.home / "put").exists())
        self.commit("copy", "Mine")
        r = self.row()
        self.assertEqual((r["status"], r["detail"].startswith("The latest check failed: ~/copy has commits")), ("ready", True))

    def test_what_can_be_wrong(self):
        (self.home / "plain").mkdir()
        for folder, text in (("~/gone", "was not found"), ("~/plain", "is not a Git folder"), ("~/server", "not on a branch that follows")):
            self.follow(git=folder)
            (self.home / "state/state.json").unlink(missing_ok=True)
            self.assertIn(text, self.row()["detail"])

    def test_it_never_asks_for_a_password(self):
        seen = []
        with mock.patch.object(self.u.subprocess, "run", lambda argv, **k: seen.append(k) or mock.Mock(returncode=0, stdout="", stderr="")):
            self.u.git({"git": "~/copy"}, "fetch")
        self.assertEqual([seen[0]["env"][k] for k in ("GIT_TERMINAL_PROMPT", "GIT_ASKPASS", "SSH_ASKPASS_REQUIRE")], ["0", "", "never"])


class Trying(Base):
    def tried(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            return self.u.main(["try", *args]), out.getvalue()

    def test_in_words(self):
        self.program("bar", 'echo "5 -> 6"; exit 10')
        self.own(update=["bar", "update"], back=["gone"], notes="text")
        code, out = self.tried()
        self.assertEqual(code, 1)
        for text in ("Task bar (bar)", "ended with code 10", "an update is waiting, 5 -> 6", "gone was not found", "must be a list of words"):
            self.assertIn(text, out)
        self.assertFalse((self.home / "state").exists(), "it only looks")
        self.own()
        self.assertEqual(self.tried("bar")[0], 0)
        self.assertIn("no app with the id foo", self.tried("foo")[1])

    def test_common_mistakes(self):
        self.own()
        for body, text in (('echo 6; exit 10', "isn't \"old -> new\""), ('echo "up to date"', "doesn't begin with a version"), ('echo no >&2; exit 1', "the check failed: no")):
            self.program("bar", body)
            self.assertIn(text, self.tried("bar")[1])

    def test_a_wrong_file(self):
        for text, why in (("{", "could not be read"), ("[]", "needs a list"), ('{"apps": 1}', "needs a list"), ('{"apps": [1]}', "app 1 needs an id"),
                          ('{"apps": [{"id": "A b", "check": ["x"]}]}', "app 1 needs an id"), ('{"apps": [{"id": "a", "check": "x y"}]}', "a needs either"),
                          ('{"apps": [{"id": "a", "check": ["x"], "git": "~/a"}]}', "a needs either"),
                          ('{"apps": [{"id": "a", "check": ["x"]}, {"id": "a", "check": ["x"]}]}', "two apps have the id a")):
            (self.home / "sources.json").write_text(text)
            code, out = self.tried()
            self.assertEqual((code, why in out), (1, True), out)
            self.assertTrue(any(why in e["why"] for e in self.u.check()["errors"]), text)


class History(Base):
    def test_all_together(self):
        now = time.time()
        def iso(t):
            return time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(t))
        self.upkeep([])
        (self.home / "history").write_text("\n".join(json.dumps(a) for a in [
            {"at": iso(now - 50).replace("+0000", ".5Z"), "name": "One", "from": "1", "to": "2", "result": "updated"},
            {"at": iso(now - 400 * 86400).replace("+0000", "Z"), "name": "Old", "from": "1", "to": "2", "result": "updated"}]))
        (self.home / "pacman.log").write_text(
            f"[{iso(now - 9 * 86400)}] [PACMAN] Running 'pacman -Syu'\n[{iso(now - 9 * 86400)}] [ALPM] upgraded mesa (1:3-1 -> 1:4-1)\n"
            f"[{iso(now - 9 * 86400 + 1)}] [ALPM] installed foo (2-1)\n[{iso(now - 400 * 86400)}] [ALPM] upgraded gone (1 -> 2)\n")
        h = self.u.history()
        self.assertEqual([a["name"] for a in h], ["One", "System packages"])
        self.assertEqual((h[1]["detail"], h[1]["lines"]), ("1 updated, 1 installed", ["foo 2-1 (installed)", "mesa 1:3-1 → 1:4-1"]))


class Words(Base):
    def test_tidy(self):
        t = self.u.tidy
        self.assertEqual(t("<!-- x -->\r\n## Hi\n\n\n\n![p](http://a/b.png)<img src='http://a'>- x"), "Hi\n\n• x")
        self.assertEqual(t("a\x1b[31mred"), "a[31mred")
        self.assertTrue(t("x" * 9000).endswith("…"))
        self.assertEqual(t(None), "")

    def test_only_safe_links(self):
        self.assertEqual([self.u.web(x) for x in ("https://a.b/c", "http://a.b", "file:///etc", "https://a b", None)], ["https://a.b/c", "", "", "", ""])

    def test_commands(self):
        for bad in ([], ["rm"], ["skip", "x"], ["pause", "x", "0"], ["pause", "x", "9999"], ["terminal", "sh"], ["terminal", "packages"], ["in-terminal", "window.1", "sh", "x"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.u.main(bad), 2, bad)


class DefaultTerminal(Base):
    opened = Terminal.opened

    def test_which_terminal(self):
        calls = []
        have = {"konsole", "ghostty", "foot", "gnome-terminal", "xfce4-terminal", "ptyxis", "wezterm", "xdg-terminal-exec"}
        settings = self.home / ".config/kdeglobals"
        settings.parent.mkdir(exist_ok=True)
        def asked(text):
            settings.write_text(text)
            with mock.patch.object(self.u.shutil, "which", lambda c: c if c in have else None), \
                 mock.patch.object(self.u.subprocess, "run", lambda argv, **_: calls.append(argv) or self.opened(argv)), \
                 contextlib.redirect_stderr(io.StringIO()):
                code = self.u.terminal(["update", "own:a"])
            if code:
                return None
            argv = calls[-1]
            self.assertEqual((argv[-4], argv[-2:]), ("in-terminal", ["update", "own:a"]))
            return argv[:argv.index(sys.executable)]
        chosen = "[General]\nTerminalApplication={}\n"
        self.assertEqual(asked(chosen.format("ghostty")), ["ghostty", "--gtk-single-instance=false", "-e"])
        self.assertEqual(asked(chosen.format("foot --app-id 'my foot'")), ["foot", "--app-id", "my foot", "-e"])
        for name, before in (("gnome-terminal", ["--"]), ("ptyxis", ["--"]), ("xfce4-terminal", ["-x"]), ("wezterm", ["start", "--"])):
            self.assertEqual(asked(chosen.format(name)), [name, *before])
        self.assertEqual(asked(chosen.format("wezterm start --cwd .")), ["wezterm", "start", "--cwd", ".", "--"])
        for text in ("", "[Other]\nTerminalApplication=ghostty\n", chosen.format("gone"), chosen.format(""), chosen.format("'")):
            self.assertEqual(asked(text), ["konsole", "--separate", "-e"], text)
        have.remove("konsole")
        self.assertEqual(asked(""), ["xdg-terminal-exec"])
        have.clear()
        self.assertIsNone(asked(chosen.format("ghostty")))


class Restart(Base):
    def setUp(self):
        super().setUp()
        self.started = time.time() - 50
        p = mock.patch.object(self.u, "plasma_started", lambda: self.started)
        p.start()
        self.addCleanup(p.stop)
        self.write("clock", "Clock")
        self.use("clock")

    def write(self, name, title):
        d = self.home / ".local/share/plasma/plasmoids" / name
        shutil.rmtree(d, ignore_errors=True)
        (d / "contents").mkdir(parents=True)
        (d / "metadata.json").write_text(json.dumps({"KPlugin": {"Name": title}}))
        (d / "contents/main.qml").write_text("Item {}")
        time.sleep(0.01)

    def use(self, *names, more=""):
        f = self.home / ".config/plasma-org.kde.plasma.desktop-appletsrc"
        f.parent.mkdir(exist_ok=True)
        f.write_text("[Containments][1]\nplugin=org.kde.panel\n" + "".join(
            f"\n[Containments][1][Applets][{i}]\nimmutability=1\nplugin={n}\n" for i, n in enumerate(names, 2)) + more)

    def names(self):
        return [w["name"] for w in self.u.show()["restart"]]

    def test_an_updated_widget(self):
        self.started = time.time() + 1
        self.assertEqual(self.names(), [])
        self.started -= 50
        self.assertEqual(self.names(), [], "the same files as before")
        before = time.time()
        self.write("clock", "Clock")
        self.write("other", "Not used")
        w = self.u.show()["restart"]
        self.assertEqual([x["name"] for x in w], ["Clock"])
        self.assertGreaterEqual(w[0]["at"], before - 0.1)
        self.assertEqual(self.names(), ["Clock"], "also the next time")
        self.started = time.time() + 1
        self.assertEqual(self.names(), [], "Plasma was restarted")

    def test_an_older_version_put_back(self):
        """Its files are older than Plasma's start, and only the folder is new in its place."""
        d = self.home / ".local/share/plasma/plasmoids"
        shutil.copytree(d / "clock", self.home / "kept")
        time.sleep(0.02)
        self.started = time.time()
        self.names()
        time.sleep(0.02)
        shutil.rmtree(d / "clock")
        (self.home / "kept").rename(d / "clock")
        self.assertEqual(self.names(), ["Clock"])

    def test_a_widget_added_just_now(self):
        self.assertEqual(self.names(), [], "Plasma has read its newest files")
        self.write("clock", "Clock")
        self.assertEqual(self.names(), ["Clock"])

    def test_without_plasma_or_with_odd_files(self):
        self.names()
        self.write("clock", "Clock")
        started, self.started = self.started, None
        self.assertEqual(self.names(), [])
        self.started = started
        self.assertEqual(self.names(), ["Clock"])
        (self.home / ".local/share/plasma/plasmoids/clock/metadata.json").write_text("[]")
        self.assertEqual(self.names(), [])
        self.use("gone")
        self.assertEqual(self.names(), [])

    def test_the_setting(self):
        mine = "\n[Containments][1][Applets][3][Configuration][General]\nrestartPlasma=true\n"
        self.assertFalse(self.u.show()["autoRestart"])
        self.use("clock", "other", more=mine)
        self.assertFalse(self.u.show()["autoRestart"], "another widget's setting")
        self.use("clock", self.u.WIDGET, more=mine)
        self.assertTrue(self.u.show()["autoRestart"])

    def test_restarting(self):
        log = self.home / "log"
        def systemctl(active, restart):
            f = self.bin / "systemctl"
            f.write_text(f'#!/bin/sh\necho "$@" >> {log}\ncase "$2" in is-active) exit {active};; *) echo broken >&2; exit {restart};; esac\n')
            f.chmod(0o755)
        systemctl(0, 0)
        self.assertEqual(self.u.main(["restart-plasma"]), 0)
        self.assertEqual(log.read_text().splitlines()[-1], "--user restart plasma-plasmashell.service")
        for active, restart, text in ((3, 0, "Log out and in"), (0, 1, "broken")):
            systemctl(active, restart)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.u.main(["restart-plasma"]), 1)
            self.assertIn(text, err.getvalue())


class RunningPlasma(Base):
    def test_start_time(self):
        """Any program will do: this one's name is changed to Plasma's."""
        before = time.time()
        code = "import ctypes,sys;ctypes.CDLL(None).prctl(15,b'plasmashell',0,0,0);print(1,flush=True);sys.stdin.read()"
        p = subprocess.Popen(["/usr/bin/python3", "-I", "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            p.stdout.readline()
            self.assertAlmostEqual(self.u.plasma_started(), before, delta=0.5)
        finally:
            p.communicate()


@unittest.skipUnless(shutil.which("plasmawindowed") and shutil.which("dbus-run-session"), "needs Plasma")
class Window(Base):
    def test_it_checks_only_when_asked(self):
        """The window opened with `open` has settings of its own, so it must not check by itself. On a panel the same widget does."""
        self.own()
        self.program("bar", 'echo x >> "$HOME/$WHERE"; echo 6')
        running = []
        for where in ("window", "panel"):
            data = self.home / where / "data"
            pkg = data / "plasma/plasmoids" / self.u.WIDGET
            shutil.copytree(CODE.parents[2], pkg)
            ui = pkg / "contents/ui"
            for name, old, new in (("Backend.qml", "interval: 60000", "interval: 800"),
                                   ("main.qml", 'Qt.application.name === "plasmawindowed"', "true" if where == "window" else "false")):
                text = (ui / name).read_text()
                self.assertEqual(text.count(old), 1, old)
                (ui / name).write_text(text.replace(old, new))
            env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")} | {
                "WHERE": "asked-" + where, "ROLLCALL_STATE": str(self.home / where / "state"), "XDG_DATA_HOME": str(data), "XDG_CONFIG_HOME": str(self.home / where / "config"),
                "XDG_CACHE_HOME": str(self.home / where / "cache"), "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software"}
            running.append(subprocess.Popen(["timeout", "20", "dbus-run-session", "--", "plasmawindowed", self.u.WIDGET], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        try:
            until = time.time() + 15
            while not (self.home / "asked-panel").exists() and time.time() < until:
                time.sleep(0.1)
            time.sleep(1.5)
        finally:
            for p in running:
                p.terminate()
                p.wait()
        self.assertTrue((self.home / "asked-panel").exists(), "on a panel")
        self.assertFalse((self.home / "asked-window").exists(), "in a window of its own")


@unittest.skipUnless(shutil.which("kpackagetool6"), "needs Plasma")
class Install(unittest.TestCase):
    def test_update_keeps_the_place_in_the_tray(self):
        """An update must not go through kpackagetool6, or Plasma takes the widget out of the tray."""
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as home:
            env = {"HOME": home, "PATH": "/usr/bin:/bin", "QT_QPA_PLATFORM": "offscreen", "LANG": "C.UTF-8"}
            run = lambda path: subprocess.run([root / "install.sh"], env=env | {"PATH": path}, capture_output=True, text=True)
            first = run("/usr/bin:/bin")
            self.assertEqual(first.returncode, 0, first.stderr)
            folder = Path(home, ".local/share/plasma/plasmoids")
            widget = folder / "io.github.villenur.rollcall"
            (widget / "contents/gone.qml").write_text("from an older version")
            fake = Path(home, "fake")
            fake.mkdir()
            (fake / "kpackagetool6").write_text("#!/bin/sh\nexit 9\n")
            (fake / "kpackagetool6").chmod(0o755)
            second = run(f"{fake}:/usr/bin:/bin")
            self.assertEqual(second.returncode, 0, second.stderr)
            names = lambda d: sorted(str(f.relative_to(d)) for f in d.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
            self.assertEqual(names(widget), names(root / widget.name))
            self.assertEqual([f.name for f in folder.iterdir()], [widget.name], "nothing is left behind")


if __name__ == "__main__":
    unittest.main()
