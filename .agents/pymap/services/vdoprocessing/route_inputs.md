# services/vdoprocessing/route_inputs.py

Notes moved out of `services/vdoprocessing/route_inputs.py`, by the name they explain (first line numbers as of the move).

## module

What the user actually edits about a route: the waypoints' positions and
how each leg is travelled. Render checkpoints key on this, not on the saved
GPX line, because the app re-fetches walking routes from the routing services
on load and can save a different line (or straight-line placeholders) without
any edit.

## photo_inputs_hash

The photos a render shows: every image path found anywhere in `obj`,
with its size and mtime, so a different (e.g. upscaled) or replaced
photo re-renders while every other edit still doesn't.

## stop_is_numbered

Whether the stop at `pos` takes the next overview pin number (overview.py's order): every stop, never a
stop-by (the walker passes every one of them, connected to the route or not), never a stop skipped in video
export, and never a return stop - it shows again the number of the stop it comes back to.

## returns_to

The position of the earlier stop that a return stop ("Add return stop": a copy at the same spot) comes
back to, else None. A stop-by beside an earlier stop is its own place; the trip's last stop ends the video
like any finish. `waypoints` may be popup dicts, which spell the flag "is_stopby".

## stopby_labels

{position: "+N"} for every stop-by and stop skipped in video export, counted in route order. The start, the
end and closed places take none; a return to one of them shows the first visit's.

## same_place

Two waypoints at the same real-world spot (a return stop and the stop it copies), within
tuning.LOOP_ROUTE_MATCH_DEGREES (~30 m) - the one rule the legs and the overview both use.
