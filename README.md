# Roll Call

**A KDE Plasma 6 widget that asks your apps one question: does anyone have an update?** It shows the answers in one list, and nothing
runs in the background between the checks.

> **Made with AI.** The code, tests and texts were written by an AI assistant, Claude by Anthropic. Ville decided what to make. Look through the
> code before you run it, and expect mistakes. The widget itself has no AI in it.

| Light | Dark | History |
|---|---|---|
| ![The list in light colours](docs/light.png) | ![The same in dark colours](docs/dark.png) | ![The history](docs/history.png) |

*With made-up apps.*

## What it does

- **One list** of waiting updates from two places:
  - [Upkeep](https://github.com/lcestou/upkeep), for apps from GitHub and other websites, and Upkeep itself
  - your own checks, for anything else ([how](#your-own-checks))
- **Checks by itself** every 30 minutes, or as you choose: from every 5 minutes to once a week, or only when you ask. *Check now* and a middle-click check at once.
- **Update** one app or all of them, in a terminal window where you see what happens.
- **Restart Plasma** with a button when a widget was updated, as Plasma runs the old version until then. It can also do that by itself when
  the last update window is closed (off by default).
- **Click an app** for what's new, and to skip a version, pause an app for 30 days or go back to an earlier version.
- **History** of what was updated in the last 120 days. On Arch Linux it has the system packages too, from pacman's log.
- **Not for system packages:** programs such as [Arch-Update](https://github.com/Antiz96/arch-update) already check and install those well.
- In the system tray it can hide while nothing waits: choose *Shown when relevant* there.

## Install

Needs Plasma 6, Python 3, and a terminal: the one chosen in System Settings > Default Applications, otherwise Konsole or `xdg-terminal-exec`. Each source is used only if it is there. For Upkeep, turn on **Add the upkeep command** in
its settings.

```sh
./install.sh
```

Then add *Roll Call* to a panel. With it, Upkeep doesn't have to start at login. Upkeep updates itself only while it runs, so the widget
says when it has a new version.

## Your own checks

Put them in `~/.config/rollcall/sources.json`. Each command is a list of words; no shell reads it unless you start one.

```json
{
  "apps": [
    {
      "id": "my-app",
      "name": "My App",
      "check": ["my-app-check"],
      "update": ["my-app-update"]
    }
  ]
}
```

| Key | Meaning |
|---|---|
| `id` | Small letters, numbers and `-` |
| `check` | Ends with code 10 and the last line `old -> new` when there is an update, with 0 and the version when there is none, and with anything else when it failed |
| `update` | Installs it, in a terminal window. Without it the app is listed as *updated by hand* |
| `back`, `previous` | Puts the earlier version back. The button shows only while the file or folder `previous` exists |
| `notes` | Prints what's new. `$OLD` and `$NEW` are the versions |
| `note`, `url` | A short text, and a page with more (`https` only) |

## For other programs

```sh
python3 ~/.local/share/plasma/plasmoids/io.github.villenur.rollcall/contents/code/updates.py waiting
```

It prints what the icon counts, without using the network: the lists `ready` and `manual` with `name`, `installed` and `latest`, as in
`upkeep status --json`, and the time of the last check in `checked` (0 when there was none). Skipped and paused updates are left out.
`open` instead of `waiting` opens the widget in a window of its own.

## Privacy

It asks GitHub which Upkeep is the newest, and runs the checks named above, which ask their own servers. Nothing else is sent. What it
remembers is in `~/.local/state/rollcall/`.

## Tests

```sh
python3 tests/test_updates.py
QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
docs/make-picture.sh
```

MIT licence.
