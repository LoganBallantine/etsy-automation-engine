#!/bin/zsh
# Installs the daily snapshot (02:00) + login catch-up agents. Run only after `python -m intel auth` works.
set -euo pipefail
cd "$(dirname "$0")/.."
for kind in daily login; do
  label="nz.untitled.etsy-intel.$kind"
  cp "launchd/$label.plist" ~/Library/LaunchAgents/
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/$label.plist
done
echo "Installed. Wake schedule (needs sudo, run once): sudo pmset repeat wakeorpoweron MTWRFSU 01:55:00"
