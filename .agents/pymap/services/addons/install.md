# services/addons/install.py

Notes moved out of `services/addons/install.py`, by the name they explain (first line numbers as of the move).

## module

Unpacks a .nvaddon (a zip) into the user's add-on folder, and removes one. Nothing is imported or run.

The archive is untrusted (docs/ADDON_PLAN.md section 5, rule 3): every name is checked before anything is written,
and the bytes are counted as they are copied, because the sizes a zip declares can lie.

## install

Installs `archive`; an add-on of the same id is replaced only after the new one has been checked.
One that runs code (a voice, a scene...) is refused unless `allow_code`: the app asks the user first, and refused
when its id is in `taken` (a built-in or other code add-on the registry would reject it for, so it never loads).
With `expect_id`, an archive holding any other id is refused. `prepare` runs on the checked add-on before anything
is replaced: if it raises, the installed version stays.

## remove

Deletes an installed add-on's folder. Only a folder directly inside `addons_dir` that holds a valid add-on
of this id: never a built-in one, never a path made from the argument.
