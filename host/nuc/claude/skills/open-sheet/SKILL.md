---
name: open-sheet
description: Open a published sheet/page URL in a new window of the main Zen browser on the desktop (desktop) over ssh. Use after publishing a sheet unless the user said not to open it.
disable-model-invocation: true
---
Details are in memory `open-sheets-in-main-zen`: `ssh 100.64.0.3 'bash -s -- <url>'` with a script that copies WAYLAND_DISPLAY, XDG_RUNTIME_DIR, HYPRLAND_INSTANCE_SIGNATURE, DISPLAY, DBUS_SESSION_BUS_ADDRESS from `/proc/<pid of /opt/zen-browser-bin/zen-bin>/environ`, then `setsid -f zen-browser --new-window <url>`. No --profile or --no-remote. Say the display result is unverified. Do not open when the user says "don't open it".
