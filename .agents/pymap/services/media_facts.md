# services/media_facts.py

Every part of the video is made by a Python process of its own, which lists all parts at its end (draft_timeline.py) and so asks some
thirty files for their length and size: 1.6 s each time. The answers are kept in `Cache/media_facts.json` by path, size and time of
change. `save()` is called by `draft()`; what another process added meanwhile is kept.