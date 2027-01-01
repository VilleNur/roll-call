# Rebuilding Roll Call

What it is for and why it is made this way. `README.md` says how to use it.

## Goal

One light widget for all update checks that don't belong to the system's package updater, so that Upkeep's window program doesn't have to run all
day. Started 2027-01-01, for a desktop PC and a laptop.

## Asked for

- Run Upkeep's command, and also be the home of other checks, such as a taskbar built from a Git branch.
- Checks by hand, an adjustable time between checks, and a history.
- Light. Nothing that the battery widget (Charge Sheet) or Culprit already does.

## Decisions

| Decision | Why |
|---|---|
| Upkeep's command instead of its tray icon | The framework it is built on (Electrobun 2.0.8) wakes the processor about 245 times a second, window closed or not: about 0.25 W on an idle laptop (one test). The command ends after 2 seconds. When Upkeep has a fixed framework, its tray icon is fine again |
| The widget tells about new versions of Upkeep | Upkeep updates itself only while its window program runs |
| A Python program that starts, answers and ends | A daemon would be one more thing running. Checking 19 apps takes 1.5 s, showing the saved answers 0.1 s |
| One timer of 5 minutes, which compares clock times | A long timer stands still while the computer sleeps, so a check could be a night late |
| Every 30 minutes, and 5 minutes is the shortest time (2027-01-01) | Ville's choice; before it was every 6 hours. A check of 21 apps takes 1.6 s, 0.6 s of processor time and 1 of the 60 requests an hour that GitHub allows an address without a login (Upkeep's own cost none when nothing is new). Shorter would need a faster timer, which runs all the time |
| No network: nobody is asked | `upkeep check` would note every app as failed |
| Own skip and pause, not Upkeep's | The same buttons work for every source. Upkeep's pause doesn't quiet an app whose check fails, and its command can't skip a version |
| An app that can't be checked is not counted on the icon | It is nothing to install, and may last for weeks |
| No system packages in the list, only in the history (2027-01-01) | Cachy-Update checks them every hour, has its own icon, lists the versions, marks kernels and tells when to restart. A first version had a row with their number and a button, which added nothing. In the history they help to see what changed on one day |
| Cachy-Update keeps its own icon (2027-01-01) | Letting this widget take its place was looked at, for fewer icons. Ville prefers the split: the system's official updates there, the extra apps here. Both hide in the system tray when nothing waits |
| `waiting` and `open` for other programs (2027-01-01) | For the alerts key of Ville's OpenDeck plugins, but made so that any program can use them. The form of `waiting` is Upkeep's, so a program that reads one can read both. Don't change it or the exit code 2 for unknown commands: the key uses them to choose between Roll Call and Upkeep |
| *Restart Plasma* is a button, and by itself only when turned on (2027-01-01) | Ville's choice. By itself only after an update started here: 3 seconds after the last window is closed, so a note typed just before is saved (the note widget saves after 1 second). Never for an app, or a widget updated elsewhere: those only get the button |
| An updated widget is found by its file times | They are compared with when `plasmashell` started, for widgets in Plasma's settings file only. So it works for every source and needs no list. `widgets` in the state has the file time of the version Plasma has: without it, a widget added just now would count as updated |
| The setting is read from Plasma's settings file | The separate window (`open`) has settings of its own, and must do the same as the widget in the tray |
| The terminal chosen in Plasma, not always Konsole (2027-01-01) | Ville uses Ghostty. Ghostty and Konsole get an option for a window of their own (`OWN_WINDOW`): otherwise they give it to a copy that is already running and end at once, and the list and *Restart Plasma* come too early. Another terminal that does so needs a line there |
| `install.sh` replaces the files of an installed widget itself | Plasma takes a widget updated with `kpackagetool6 -u` out of the system tray and forgets its settings there. It happened on 2027-01-01. The same as in TodayClasses |
| `open` uses `plasmawindowed` | Plasma has no way to open a widget in the tray from outside unless it has a keyboard shortcut. The window is a second copy of the widget with settings of its own, so it has no settings button, and the one in the tray reads the saved list again every 5 minutes while something waits. A second start brings the same window back |
| Updates run in a terminal window, in a systemd scope of their own | They can ask questions. An update that restarts Plasma would otherwise end itself half way |
| Own checks are lists of words in a file, not a settings page | No shell to quote for, and they are set once |
| All names and notes are plain text, notes without pictures and link addresses, links only `https` | They come from strangers. Qt would show HTML in them and fetch its pictures |

## Compared

[Apdatifier](https://github.com/exequtic/apdatifier) 2.10.0, read and not installed (2027-01-01): a maintained widget (MIT, since 2023) for pacman, AUR,
Flatpak, widgets from KDE's store, firmware and news. Good as the only updater of an Arch computer. Not a replacement for this widget:

- No Upkeep, and no way to add own checks.
- Everything else it does, Arch-Update and fwupd do here already, so it would count the same packages twice.
- Its check of store widgets goes by name and downloads the store's whole list each time (1,713 items, 18 requests, 7.9 MB). A widget built from a Git branch
  would be offered the store's version once that has a higher number.

## Left out

- Firmware: fwupd checks it daily, and on these two computers it covers only the Secure Boot lists, not the BIOS.
- "Restart needed": Ville's system updater already tells it (2027-01-01).
- Updates of local AI programs: they have a manager of their own.

## How to test

The commands in `README.md`. They use made-up programs in a made-up home folder: never test *Update* on real apps.

Measured 2027-01-01 with the widget alone: 1 wake-up in 25 s at rest, no measurable processor time.
