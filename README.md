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

## Install or update

You need Plasma 6, Python 3.9 or newer, and a terminal program. Notifications use `notify-send` (package `libnotify`). No root is needed.

```bash
git clone https://github.com/VilleNur/roll-call.git
cd roll-call
./install.sh
```

Then right-click a panel, choose *Add or Manage Widgets* and add **Roll Call**. To have it in the system tray instead, right-click the tray's arrow,
choose *Configure System Tray* and turn it on under *Entries*.

To update, run `git pull` and `./install.sh` in the same folder, and restart Plasma. Your settings stay. Don't update it with `kpackagetool6 -u`:
Plasma then takes it out of the system tray.

Updates open in the terminal chosen in *System Settings > Default Applications*, otherwise in Konsole or with `xdg-terminal-exec`. It is tested
with Ghostty and Konsole. GNOME Terminal, Ptyxis, Xfce Terminal and WezTerm are started as their manuals say, and others with `-e`, which most of them take.

## What it can check

### Apps in Upkeep

[Upkeep](https://github.com/lcestou/upkeep) follows apps that are released on GitHub and other websites. Add your apps there, and turn on **Add the upkeep
command** in its settings. Roll Call then lists them by itself. Upkeep doesn't have to start at login any more. It updates itself only while it
runs, so Roll Call tells when there is a new version of it.

### Your own checks

For everything else, write the file `~/.config/rollcall/sources.json`. This one has both kinds of checks, a Git folder and a command:

```json
{
  "apps": [
    {
      "id": "my-widget",
      "name": "My Widget",
      "git": "~/src/my-widget",
      "update": ["./install.sh"]
    },
    {
      "id": "my-app",
      "name": "My App",
      "check": ["my-app-check"],
      "update": ["my-app-update"]
    }
  ]
}
```

- **A Git folder** is something you cloned and install from there. Roll Call looks for new commits on the branch it follows and lists them as what's
  new. *Update* brings them in and then runs your `update` command in that folder. If that fails, the folder goes back to the version it had.
  Changes you made yourself are never thrown away.
- **A command** is a small program of your own. It ends with code 10 and the last line `old -> new` when there is an update, such as `1.2 -> 1.3`,
  and with code 0 and the version when there is none. Any other code means that the check failed.

**Try it** before you trust it. This says in words what each check gives, and installs nothing:

```bash
python3 ~/.local/share/plasma/plasmoids/io.github.villenur.rollcall/contents/code/updates.py try
```

| Key | Meaning |
|---|---|
| `id` | Small letters, numbers and `-`, different for each app |
| `name` | The name in the list |
| `git` or `check` | The folder, or the command. One of them |
| `update` | Installs it, in a terminal window. Without it the app is listed as *updated by hand* |
| `back`, `previous` | Puts the earlier version back. The button shows only while the file or folder `previous` exists |
| `notes` | Prints what's new. `$OLD` and `$NEW` are the versions |
| `note`, `url` | A short text, and a page with more (`https` only) |

Each command is a list of words, and no shell reads it unless you start one. Commands get `ROLLCALL=1`, so a script of yours can leave out its own
question about restarting Plasma.

## For other programs

```bash
python3 ~/.local/share/plasma/plasmoids/io.github.villenur.rollcall/contents/code/updates.py waiting
```

It prints what the icon counts, without using the network: the lists `ready` and `manual` with `name`, `installed` and `latest`, as in
`upkeep status --json`, and the time of the last check in `checked` (0 when there was none). Skipped and paused updates are left out.
`open` instead of `waiting` opens the widget in a window of its own.

## Privacy

Before each check it connects to GitHub to see whether the network works, and if you use Upkeep, it asks there for Upkeep's newest version. Upkeep and your
own checks ask their own servers. Nothing about you or your apps is sent by Roll Call itself.

What it remembers is in `~/.local/state/rollcall/`: the last answers, what you skipped or paused, and the history of your own checks.

## Uninstall

Remove the widget from the panel or the tray, and then:

```bash
kpackagetool6 -t Plasma/Applet -r io.github.villenur.rollcall
rm -r ~/.local/state/rollcall
```

Your own checks are in `~/.config/rollcall/`.

## Tests

```bash
python3 tests/test_updates.py
QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
docs/make-picture.sh
```

The second and third need Plasma 6.

## Problems and ideas

See [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md) for anything that could put a computer at risk. Why it is made this way is in
[REBUILD.md](REBUILD.md). The licence is [MIT](LICENSE).
