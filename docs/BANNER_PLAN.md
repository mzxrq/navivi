# Banner plan: stop kinds, recent place name, page layout without our art

Written 2026-12-09, to be built after 17:40. Nothing here is built yet. Tick items off as they land.

## 1. Banners per stop kind (normal / stop-by / closed)

A banner gets `kinds`: a list of `normal`, `stopby`, `closed`; empty or missing = every kind (existing banners keep working).

- [x] Python `layout.py`: validate `kinds` on `custom…` entries (and on items, below); `fingerprint` already hashes settings.hud.
- [x] Python: the kind of a stop clip is the stop's own (`isStopBy`, closed flag); the kind of a leg clip is the kind of the stop it arrives at. A banner whose kinds do not include it is skipped (`themed_leg.write_banners`, stop clips in `cards.custom_card` callers, `page_compose` banner list).
- [x] Items inside a banner take the same `kinds` filter (one line changes per kind, e.g. closed place shows its notice instead of the place name).
- [x] Frontend `pageModel.ts`: `Banner.kinds`, `Item.kinds`, round-trip in `bannersFromHud` / `hudWithBanners`.
- [ ] Frontend `PageLayoutEditor` / `BannerItemsEditor`: "Shows for" dropdown (Every stop, Normal stops, Stop-bys, Closed places) on a banner and on an item; the preview has a kind switch so each variant can be laid out.
- [ ] Tests: `test_themed_leg.py`, `test_page_compose.py`, `PageLayoutEditor.test.tsx`; lingui extract + compile; docs/addons/data.md and CODEMAP.

## 2. "Recent place name" text source (needs the user's answer)

Open question: which meaning? (1) last stop passed, always a name, including the leg's start; (2) the place the walker is nearest to now, including landmarks and stop-bys; (3) "Previous stop name" showed blank, a bug to fix.
Default if no answer: (1), as `recent_place` beside `place_name` in TEXT_SOURCES (layout.py, cards.waypoint_texts or `_counters`, pageModel.ts, BannerItemsEditor.tsx).

## 3. Page layout when the user uses none of our shapes or background (needs the user's answer)

Open question: (1) a section whose background is the user's own image or color; (2) skip the sections entirely and place only banners on an empty page; (3) other.
Default if no answer: (2) first, since `sections: []` already composes a plain page; then (1) as a new section kind.

## Order

1 (kinds) -> 2 (recent place) -> 3 (page layout). Commit each separately; no Co-Authored-By lines; push to `chore/*` branch, not main.
