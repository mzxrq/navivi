# services/addons/loader.py

Notes moved out of `services/addons/loader.py`, by the name they explain (first line numbers as of the move).

## module

Imports a code add-on's class, and only if the user enabled it (docs/ADDON_PLAN.md section 5, rules 1 and 2).

The enabled list is `enabled.json` inside the add-ons folder: `{"enabled": ["robot"]}`, written by the app's own
settings screen. It is read from there and from nowhere else: not from `job_config.json`, not from a project folder,
so a shared project or `.nvv` can never switch an add-on on. Add-ons that ship inside the app run without being listed.

## load

The class named by the manifest's `entry` ("module:Class"). Any failure is a ManifestError naming the add-on.
shortcut: the module is one file, `<folder>/<module>.py` (dots mean folders); an add-on that needs helpers
reads them itself. Allow imports between its own files when a real add-on asks.
`check_enabled=False` exists only for `addon_check`, run by an author on a folder they chose; the app never passes it.
