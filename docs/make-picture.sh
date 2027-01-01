#!/usr/bin/env bash
# Makes docs/light.png, docs/dark.png and docs/history.png: the real widget and helper, with made-up apps.
# Everything runs in a temporary home folder with a session bus of its own. Needs plasmawindowed and Breeze.
# KEEP=1 keeps the temporary folder and prints it, to read the logs.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
id=io.github.villenur.rollcall
work=$(mktemp -d)
if [[ ${KEEP:-} ]]; then echo "$work"; else trap 'rm -rf "$work"' EXIT; fi
home=$work/home
mkdir -p "$home/.local/bin" "$work/arch" "$work/rollcall"
cp -R "$id" "$work/pkg"
find "$work/pkg" -name __pycache__ -prune -exec rm -r {} +

python3 - "$work" "$home" <<'E'
import json, sys, time
from pathlib import Path
work, home = Path(sys.argv[1]), Path(sys.argv[2])
now = time.time()
iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - ago))
def row(i, name, old, new, status="fresh", **more):
    return {"id": i, "name": name, "by": i.split(":")[0], "installed": old, "latest": new, "status": status, "detail": "", "notes": "", "url": "",
            "published": "", "size": 0, "running": False, "back": [], **more}
rows = [
    row("upkeep:paint", "Paint Studio", "2.4.1", "2.5.0", "ready", size=89e6, published=iso(7300), url="https://example.org/", back=["2.4.0"],
        notes="New\n• Brushes can be sorted into folders\n• Opens large pictures twice as fast\n\nFixed\n• The colour picker showed the wrong colour on a second screen"),
    row("upkeep:console", "Retro Console", "1.8", "1.9", "ready", size=34e6, published=iso(90000), running=True),
    row("own:taskbar", "Task Bar Plus", "3.0-41", "3.0-47", "ready"),
    row("upkeep:maps", "Offline Maps", "0.9", "1.0", "failing", detail="The new release has no file for Linux."),
    row("upkeep:notes", "Notes Plugin", "1.1", "1.2", "ready"),
    row("self:upkeep", "Upkeep", "1.0", "1.0")] + [row(f"upkeep:a{n}", f"App {n}", "1.0", "1.0") for n in range(11)]
(work / "rollcall/state.json").write_text(json.dumps({"checked": now - 760, "rows": rows, "skip": {"upkeep:notes": "1.2"}}))
lists = {k: [{"key": r["id"][7:], "name": r["name"], "installed": r["installed"], "latest": r["latest"]} for r in rows if r["by"] == "upkeep" and r["status"] == k]
         for k in ("ready", "manual", "held", "failing")}
(work / "status").write_text(json.dumps({"version": "1.0", "counts": {}, **lists}))
h = [("Retro Console", "1.7", "1.8", "updated", 9000, ""), ("Offline Maps", "1.0-beta", "0.9", "restored", 95000, ""),
     ("Paint Studio", "2.4.0", "2.4.1", "updated", 99000, ""), ("Paint Studio", "2.3", "2.4.0", "rolled_back", 400000, "")]
(work / "past").write_text("\n".join(json.dumps({"name": n, "from": a, "to": b, "result": r, "at": iso(t), "detail": d}) for n, a, b, r, t, d in h))
log = lambda t, *p: "".join(f"[{time.strftime('%Y-%m-%dT%H:%M:%S+0000', time.gmtime(now - t))}] [ALPM] upgraded {x}\n" for x in p)
(work / "pacman.log").write_text(log(700000, "mesa (1 -> 2)", "zlib (1 -> 2)") + log(12000, "firefox (150.0-1 -> 150.1-1)", "linux (7.1-1 -> 7.1-2)", "mesa (1:27.1-1 -> 1:27.2-1)"))
(work / "arch/last_updates_check").write_text("curl 8.1-1 -> 8.2-1\nsqlite 3.50-1 -> 3.51-1\n")
(home / ".local/bin/upkeep").write_text(f'#!/bin/sh\n[ "$1" = status ] && cat {work}/status\n[ "$1" = history ] && cat {work}/past\nexit 0\n')
(home / ".local/bin/arch-update").write_text("#!/bin/sh\n")
E
chmod +x "$home"/.local/bin/*

# The widget's two parts in one window, grabbed as a picture.
main=$work/pkg/contents/ui/main.qml
sed -i '0,/^import QtQuick.Layouts$/s//&\nimport QtQuick.Window/; $ d' "$main"
cat >> "$main" <<'E'
    property QtObject shotWindow: Window {
        visible: true; width: shot.width; height: shot.height; color: "transparent"
        Item {
            id: shot
            width: 460; height: col.height + 40
            Column {
                id: col; x: 20; y: 20; spacing: 14
                Rectangle {
                    width: 420; height: 44; radius: 10; color: K.Theme.backgroundColor; border.color: Qt.alpha(K.Theme.textColor, 0.2)
                    Loader { width: 44; height: 44; anchors.centerIn: parent; sourceComponent: root.compactRepresentation }
                }
                Rectangle {
                    width: 420; height: 600; radius: 10; color: K.Theme.backgroundColor; border.color: Qt.alpha(K.Theme.textColor, 0.2)
                    Loader { id: full; anchors { fill: parent; margins: 8 } sourceComponent: root.fullRepresentation }
                }
            }
        }
        Timer { interval: 1500; running: true; onTriggered: { if (HISTORY) root.showHistory(true); else full.item.openRow = "upkeep:paint"; later.start() } }
        Timer { id: later; interval: 900; onTriggered: shot.grabToImage(r => { console.warn("SHOT", r.saveToFile(OUT)); Qt.quit() }, Qt.size(shot.width * 2, shot.height * 2)) }
    }
}
E

shoot() { # name, colours, Plasma theme, icons, history or not
    local d=$work/$1
    mkdir -p "$d"/{config,data/plasma/plasmoids,cache}
    cp -R "$work/pkg" "$d/data/plasma/plasmoids/$id"
    sed -i "s#OUT)#\"$work/$1.png\")#; s#(HISTORY)#($5)#" "$d/data/plasma/plasmoids/$id/contents/ui/main.qml"
    { cat "/usr/share/color-schemes/$2.colors"; printf '[Icons]\nTheme=%s\n' "$4"; } > "$d/config/kdeglobals"
    printf '[Theme]\nname=%s\n' "$3" > "$d/config/plasmarc"
    env -u WAYLAND_DISPLAY -u DISPLAY HOME="$home" LC_ALL=C.UTF-8 \
        ROLLCALL_STATE="$work/rollcall" ROLLCALL_ARCH_STATE="$work/arch" ROLLCALL_PACMAN_LOG="$work/pacman.log" ROLLCALL_CONFIG="$work/none" ROLLCALL_ONLINE=127.0.0.1:1 \
        XDG_CONFIG_HOME="$d/config" XDG_DATA_HOME="$d/data" XDG_STATE_HOME="$d/state" XDG_CACHE_HOME="$d/cache" \
        QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=kde QT_QUICK_BACKEND=software QT_FORCE_STDERR_LOGGING=1 \
        timeout 25 dbus-run-session -- plasmawindowed "$id" > "$d/log" 2>&1 &
    local pid=$!
    for _ in {1..100}; do
        ! grep -q 'SHOT true' "$d/log" 2>/dev/null || break
        sleep 0.2
    done
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    [[ -s $work/$1.png ]] || { echo "No picture ($1):"; tail -n 30 "$d/log"; return 1; }
}
shoot light BreezeLight breeze-light breeze false & a=$!
shoot dark BreezeDark breeze-dark breeze-dark false & b=$!
shoot history BreezeLight breeze-light breeze true & c=$!
wait "$a"; wait "$b"; wait "$c"
mv "$work"/{light,dark,history}.png docs/
echo "docs/light.png docs/dark.png docs/history.png"
