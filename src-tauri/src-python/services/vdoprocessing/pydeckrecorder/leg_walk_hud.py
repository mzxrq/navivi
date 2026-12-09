"""The walking leg's live HUD: the summary card, the elevation profile, the compass and a project's themed cards."""

import asyncio
import base64
import json
from typing import Any, Dict, List, Optional, Tuple

from services import tuning

from .elevation import profile_card, usable_heights
from .leg_hud import _css_rgba, _heading_label, _walk_headings


class LegHud:
    """`themed_now`: the walk frame and banner stretch the themed cards show (the recorder moves them)."""

    def __init__(
        self, page, *, themed, hud_card_png, remaining_km, total_leg_km, output_size, theme, hud_labels, df_raw,
        smooth_df, banner_items,
    ) -> None:
        self.page, self.themed, self.hud_card_png = page, themed, hud_card_png
        self.remaining_km, self.total_leg_km, self.output_size = remaining_km, total_leg_km, output_size
        self.theme, self.hud_labels, self.df_raw, self.smooth_df = theme, hud_labels, df_raw, smooth_df
        self.card_cache: Dict[Tuple[int, int, bool], str] = {}
        self.card_shown: Optional[str] = None
        self.elev = None
        self.headings = _walk_headings(
            smooth_df["lon"].tolist(), smooth_df["lat"].tolist(), float(tuning.RESIDENTIAL_COMPASS_HEADING_WINDOW_M))
        self.themed_now: Dict[str, Any] = {"index": 0, "window": (0, len(banner_items) - 1)}
        self.windows: List[tuple] = [self.themed_now["window"]]

    async def install_elevation(self) -> None:
        # [NOTE] [Heatmap] With the heatmap's heights, an elevation profile sits bottom-left, level with the
        # summary card, and its marker follows the walker.
        if "ele" in self.df_raw.columns:
            scale = self.output_size[1] / 1080.0
            palette = tuning.ui_theme(self.theme)
            label = palette["card_label"]
            self.elev = profile_card(
                self.df_raw[["lat", "lon"]].values.tolist(), self.df_raw["ele"].tolist(),
                (int(tuning.LEG_ELEVATION_CARD_SIZE[0]), int(tuning.LEG_ELEVATION_CARD_SIZE[1])),
                self.hud_labels["elevation_profile"],
                {"text": _css_rgba(palette["card_text"]), "label": _css_rgba(label),
                 "fill": _css_rgba((*label[:3], 40))},
            )
            if self.elev is not None:
                await self.page.evaluate(
                    """([svg, bg, left, scale]) => {
                        const card = document.createElement('div');
                        card.id = 'hud-elev-card';
                        card.innerHTML = svg;
                        Object.assign(card.style, {
                            position: 'fixed', left: left + 'px', bottom: '32px', zIndex: 1000,
                            background: bg, borderRadius: '24px', boxShadow: '0 6px 20px rgba(0,0,0,0.35)',
                            fontFamily: '"Noto Sans JP", sans-serif', transformOrigin: 'bottom left',
                            transform: `scale(${scale})`, lineHeight: 0,
                        });
                        document.body.appendChild(card);
                    }""",
                    [self.elev[0], _css_rgba(palette["card_bg"]), tuning.LEG_CARD_MARGIN_PX + 20, scale],
                )

    async def set_elev(self, share: float) -> None:
        """The profile's marker at this share of the leg, the card's bottom level with the summary card's."""
        if self.elev is None:
            return
        x, y = self.elev[1](share)
        await self.page.evaluate(
            """([x, y]) => {
                const marker = document.getElementById('elev-marker');
                if (marker) marker.setAttribute('transform', `translate(${x},${y})`);
                const card = document.getElementById('hud-elev-card');
                const beside = document.getElementById('hud-card-img') || document.getElementById('hud-card');
                if (card && beside && beside.offsetHeight) {
                    card.style.bottom = (window.innerHeight - beside.getBoundingClientRect().bottom) + 'px';
                }
            }""",
            [x, y],
        )

    async def set_card(self, rem_m: float, rem_min: int, arrived: bool = False) -> None:
        """Swaps in the summary-card image for these numbers (rendered
        once per distinct value) and waits for it to decode; moves the
        elevation marker along with it."""
        path_km = self.total_leg_km if arrived else float(self.remaining_km.iloc[0])
        await self.set_elev(1.0 if arrived else 1.0 - rem_m / (path_km * 1000.0) if path_km > 0 else 0.0)
        if self.themed:
            await self.show_themed(rem_m, arrived)
        if self.hud_card_png is None:
            return
        key = (int(round(rem_m)), int(rem_min), arrived)
        src = self.card_cache.get(key)
        if src is None:
            # Walking frames count down the smoothed path, the arrival frame is the raw leg.
            path_m = (self.total_leg_km if arrived else float(self.remaining_km.iloc[0])) * 1000.0
            share = min(1.0, key[0] / path_m) if path_m > 0 else 1.0
            png = self.hud_card_png(key[0] / 1000.0, key[1] * 60.0, arrived, share)
            src = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            self.card_cache[key] = src
        if self.card_shown == src:
            return
        self.card_shown = src
        await self.page.evaluate(
            """async (src) => {
                const img = document.getElementById('hud-card-img');
                if (!img) return;
                img.src = src;
                try { await img.decode(); } catch (e) {}
            }""",
            src,
        )

    def needle_js(self, index: int) -> str:
        deg = self.headings[min(index, len(self.headings) - 1)] if self.headings else 0.0
        point, deg_text = _heading_label(deg).split(" ", 1)
        return (
            "const np = document.getElementById('hud-compass-pointer');"
            f" if (np) np.setAttribute('transform', 'rotate({deg} 60 60)');"
            " const nd = document.getElementById('hud-compass-letter');"
            f" if (nd) nd.textContent = {json.dumps(point)};"
            " const nl = document.getElementById('hud-compass-label');"
            f" if (nl) nl.textContent = {json.dumps(deg_text)};"
        )

    async def prepare_themed(
        self, banner_items, banner_stop_items, stopby_frames_ok, stopby_chain, landmarks, dest_label, chain_badges,
    ) -> None:
        # Themed HUD: every picture the walk can show is drawn now, then swapped in as the numbers change.
        if self.themed:
            def _nearest(lat, lon) -> int:
                return int(((self.smooth_df["lat"] - lat) ** 2 + (self.smooth_df["lon"] - lon) ** 2).to_numpy().argmin())

            whole_km = float(self.remaining_km.iloc[0]) if len(self.remaining_km) else 0.0
            shares = [1.0 - float(km) / whole_km if whole_km > 0 else 0.0 for km in self.remaining_km]
            passed_at: List[int] = []
            self.windows = [self.themed_now["window"]]
            if banner_stop_items and stopby_frames_ok:
                for s in stopby_chain:
                    passed_at.append(max(_nearest(s[2], s[3]), passed_at[-1] if passed_at else 0))
                ends = banner_stop_items + [len(banner_items) - 1]
                self.windows = [(banner_stop_items[k - 1] if k else 0, end) for k, end in enumerate(ends)]
                self.themed_now["window"] = self.windows[0]
            named = [lm for lm in (landmarks or []) if lm.get("label")]
            places = self.themed.places_of(
                banner_items, dest_label, chain_badges or (None, None),
                {str(lm["label"]) for lm in named if not lm.get("connect_to_route")})
            via_glyphs = [places[i].glyph for i in banner_stop_items]
            await asyncio.to_thread(
                self.themed.prepare, self.output_size, places,
                [(shares[i], glyph) for i, glyph in zip(passed_at, via_glyphs)], shares, self.headings, self.windows,
                bool(tuning.RESIDENTIAL_SHOW_COMPASS),
                usable_heights(self.df_raw["ele"].tolist(), len(self.df_raw)) if "ele" in self.df_raw.columns else None)
            await self.themed.start(self.page)

    async def show_themed(self, rem_m: float, arrived: bool) -> None:
        """The themed cards for this moment; the elevation card rides above the progress rail."""
        whole_m = float(self.remaining_km.iloc[0]) * 1000.0 if len(self.remaining_km) else 0.0
        share = 1.0 if arrived else 1.0 - rem_m / whole_m if whole_m > 0 else 0.0
        if arrived:
            self.themed_now.update(index=len(self.headings) - 1, window=self.windows[-1])
        heading = self.headings[max(0, min(self.themed_now["index"], len(self.headings) - 1))] if self.headings else 0.0
        await self.themed.show(self.page, share, heading, self.themed_now["window"], self.themed_now.get("seconds", 1e9))
        top = self.themed.rail_top()
        if self.elev is not None and top is not None:
            await self.page.evaluate(
                """(bottom) => {
                    const card = document.getElementById('hud-elev-card');
                    if (card) card.style.bottom = bottom + 'px';
                }""",
                self.output_size[1] - top + 12 * self.themed.unit,
            )
