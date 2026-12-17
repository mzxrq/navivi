# services/addons/__init__.py

Notes moved out of `services/addons/__init__.py`, by the name they explain (first line numbers as of the move).

## found

Rescans only when the signature of the add-on folders changed, so a lookup per card costs a few stats.
shortcut: files other than addon.json are not watched (they are never read here); an add-on's own files are
read fresh by whoever uses them.
