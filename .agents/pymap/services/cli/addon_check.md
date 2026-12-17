# services/cli/addon_check.py

Notes moved out of `services/cli/addon_check.py`, by the name they explain (first line numbers as of the move).

## module

`python main.py addon_check <folder>`: an author's check of an add-on folder (docs/addons/README.md).

It reads addon.json, imports the add-on's class WITHOUT the add-on being enabled (`loader.load(check_enabled=False)`:
this runs the author's own code, so it is only for a folder they chose), checks the class against its protocol, runs
the folder's own `tests/` and makes one real sample (a voice line, a one-second photo clip). Prints one JSON object.
