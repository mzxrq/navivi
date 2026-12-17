# services/addons/manifest.py

Notes moved out of `services/addons/manifest.py`, by the name they explain (first line numbers as of the move).

## module

Reads and checks an add-on's addon.json. One plain message per bad field. Reading only: nothing here imports
an add-on's code (docs/ADDON_PLAN.md section 5).

## SUPPORTED_API

The `api` numbers this app accepts. Policy (docs/addons/README.md): a breaking change raises API_VERSION and the core keeps
the previous number for one release, i.e. this becomes `frozenset({API_VERSION, API_VERSION - 1})` for that release.
