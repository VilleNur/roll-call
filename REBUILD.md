# Rebuilding Roll Call

What it is for and why it is made this way. `README.md` says how to use it.

## Goal

One light widget for all update checks that don't belong to the system's package updater, so that Upkeep's window program doesn't have to run all
day. Started 2027-01-01.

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
| Every 30 minutes, and 5 minutes is the shortest time (2027-01-01) | Before it was every 6 hours. A check of 21 apps takes 1.6 s, 0.6 s of processor time and 1 of the 60 requests an hour that GitHub allows an address without a login (Upkeep's own cost none when nothing is new). Shorter would need a faster timer, which runs all the time |
| No network: nobody is asked | `upkeep check` would note every app as failed |
| Own skip and pause, not Upkeep's | The same buttons work for every source. Upkeep's pause doesn't quiet an app whose check fails, and its command can't skip a version |
| An app that can't be checked is not counted on the icon | It is nothing to install, and may last for weeks |
| No system packages in the list, only in the history (2027-01-01) | Cachy-Update checks them every hour, has its own icon, lists the versions, marks kernels and tells when to restart. A first version had a row with their number and a button, which added nothing. In the history they help to see what changed on one day |
| The system's updater keeps its own icon (2027-01-01) | Letting this widget take its place was looked at, for fewer icons. The split is clearer: the system's official updates there, the extra apps here. Both hide in the system tray when nothing waits |
| `waiting` and `open` for other programs (2027-01-01) | For a key on a Stream Deck, but made so that any program can use them. The form of `waiting` is Upkeep's, so a program that reads one can read both. Don't change it or the exit code 2 for unknown commands: the key uses them to choose between Roll Call and Upkeep |
| *Restart Plasma* is a button, and by itself only when turned on (2027-01-01) | By itself only after an update started here: 3 seconds after the last window is closed, so a note typed just before is saved (the note widget saves after 1 second). Never for an app, or a widget updated elsewhere: those only get the button |
| An updated widget is found by its file times | They are compared with when `plasmashell` started, for widgets in Plasma's settings file only. So it works for every source and needs no list. `widgets` in the state has the file time of the version Plasma has: without it, a widget added just now would count as updated |
| The setting is read from Plasma's settings file | The separate window (`open`) has settings of its own, and must do the same as the widget in the tray |
| The terminal chosen in Plasma, not always Konsole (2027-01-01) | Not everyone has Konsole. `TERMINALS` has what each one wants before the command, from their manuals; GNOME Console isn't there, because its manual didn't say |
| The helper waits for the command in the window, not for the terminal | Many terminals give the window to a copy that is already running and end at once. Then the list and *Restart Plasma* came too early. The command locks a small file for as long as it runs |
| `git` as a ready-made kind of check (2027-01-01) | The same check written by hand took 360 characters of shell. It has no rebase, no stash and no force: a folder with commits of its own is only reported |
| `git` never asks for a password | A window for it would come up at every check. Saved logins and keys still work |
| `try` for own checks | Before, a mistake showed only as a failed check in the widget |
| No *Add app* button yet | Upkeep has one. A button here could pass a GitHub link on to `upkeep add`, so that there is still only one list |
| `install.sh` replaces the files of an installed widget itself | Plasma takes a widget updated with `kpackagetool6 -u` out of the system tray and forgets its settings there. It happened on 2027-01-01. The same as in TodayClasses |
| `open` uses `plasmawindowed` | Plasma has no way to open a widget in the tray from outside unless it has a keyboard shortcut. The window is a second copy of the widget with settings of its own, so it has no settings button, and the one in the tray reads the saved list again every 5 minutes while something waits. A second start brings the same window back |
| That window checks only when asked | It can't know what the widget on the panel is set to, and checked every 30 minutes even with *Only when I ask* |
| Dates are in English, like the other texts | With Finnish dates on an English computer it said "31 tammi 2027" |
| The options stay as they are (2027-01-01) | Each was tried and none repeats another. Ten times between checks are many, but it is one short menu |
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

- Firmware: fwupd checks it daily.
- "Restart needed": the system's updater already tells it.
- Updates of local AI programs: they have a manager of their own.

## How to test

The commands in `README.md`. They use made-up programs in a made-up home folder: never test *Update* on real apps.

Measured 2027-01-01 with the widget alone: 1 wake-up in 25 s at rest, no measurable processor time.
