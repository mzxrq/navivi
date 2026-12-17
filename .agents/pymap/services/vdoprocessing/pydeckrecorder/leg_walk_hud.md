# services/vdoprocessing/pydeckrecorder/leg_walk_hud.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_walk_hud.py`, by the name they explain (first line numbers as of the move).

## LegHud.install_elevation.(line 35: `if "ele" in self.df_raw.columns:`)

[NOTE] [Heatmap] With the heatmap's heights, an elevation profile sits bottom-left, level with the
summary card, and its marker follows the walker.

## LegHud.set_card

Swaps in the summary-card image for these numbers (rendered
once per distinct value) and waits for it to decode; moves the
elevation marker along with it.
