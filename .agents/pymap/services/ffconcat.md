# services/ffconcat.py

Notes moved out of `services/ffconcat.py`, by the name they explain (first line numbers as of the move).

## concat_entry

`file '<path>'` with forward slashes and a quote inside the path escaped as FFmpeg expects (`'\''`).

Without the escape a folder such as C:\Users\O'Brien\... makes FFmpeg reject the whole list.
