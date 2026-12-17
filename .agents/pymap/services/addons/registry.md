# services/addons/registry.py

Notes moved out of `services/addons/registry.py`, by the name they explain (first line numbers as of the move).

## scan

Built-in add-ons first, then each user folder in order. A user add-on may replace a built-in of the same id
only if both are data add-ons: a user folder must never take over built-in code. Two user add-ons with one id:
the first wins, the second is a problem.
