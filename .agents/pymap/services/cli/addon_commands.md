# services/cli/addon_commands.py

Notes moved out of `services/cli/addon_commands.py`, by the name they explain (first line numbers as of the move).

## module

Add-on actions for the frontend (main.py addons_list, addon_install, addon_remove, addon_enable,
addon_catalog,
addon_install_catalog). Nothing here imports an add-on's code.

## addons_list

Every add-on found, with its settings schema (for a generated form), and every folder that could not be read
with the reason. `builtin` add-ons ship with the app; the rest were installed by the user. With {"lang": "ja"} an
add-on's own locales/ja.json gives its `name` and, per setting, a `label`.

## _call_addon

Runs `<prefix><action>` on an instance of an enabled add-on's entry class (so its constructor takes no arguments): the one place a new add-on action is routed, so a
new action needs no Rust or main.py change. `loader.load` refuses an add-on that is not installed, not a code
add-on or not enabled, so Rust has no list to keep.
