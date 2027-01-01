#!/usr/bin/env bash
# Installs or updates the Roll Call widget for the current user, from this folder (no root needed).
# A running widget changes only after Plasma restarts. Its settings are not touched.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
id=io.github.villenur.rollcall
find "$id" -name __pycache__ -prune -exec rm -r {} +
# Asked from another folder: here it would find the folder with the same name instead.
if (cd / && kpackagetool6 -t Plasma/Applet -s "$id") >/dev/null 2>&1; then
    kpackagetool6 -t Plasma/Applet -u "./$id"
    echo "To use the new version now: systemctl --user restart plasma-plasmashell"
else
    kpackagetool6 -t Plasma/Applet -i "./$id"
    echo "Right-click the panel > Add or Manage Widgets > Roll Call."
fi
