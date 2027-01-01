#!/usr/bin/env bash
# Installs or updates the Roll Call widget for the current user, from this folder (no root needed).
# A running widget changes only after Plasma restarts. Its settings are not touched.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
id=io.github.villenur.rollcall
find "$id" -name __pycache__ -prune -exec rm -r {} +
widget="${XDG_DATA_HOME:-$HOME/.local/share}/plasma/plasmoids/$id"
if [[ -f $widget/metadata.json ]]; then
    # Not with kpackagetool6 -u: Plasma then takes the widget out of the system tray, with its settings.
    work=$(mktemp -d "${widget%/*}/.rollcall-XXXXXX")
    trap 'rm -rf "${work:?}"' EXIT
    cp -R "$id" "$work/new"
    mv "$widget" "$work/old"
    mv "$work/new" "$widget" || { mv "$work/old" "$widget"; exit 1; }
    echo "Updated $widget"
    echo "To use the new version now: systemctl --user restart plasma-plasmashell"
else
    kpackagetool6 -t Plasma/Applet -i "./$id"
    echo "Right-click the panel > Add or Manage Widgets > Roll Call."
fi
