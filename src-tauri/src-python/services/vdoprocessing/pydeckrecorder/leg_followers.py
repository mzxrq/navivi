"""Follow-up cards: off-route stop-bys shown without walking, in order, right after the stop they pop up at
("pops_after": "" = the departure stop, else that connected stop-by's waypoint id)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

from services import tuning

from .leg_camera import _ease_in_out_cubic, _fit_view_for_path
from .leg_photo_card import LegClip
from .leg_view import _leg_bands, _off_screen
from .leg_voice import VoiceClock
from .leg_walk_hud import LegHud
from .leg_walk_state import WalkState
from .stopby_pause import _FRAME_SHOT, _play_stopby_photo_pause
from .themed_leg import ThemedLegHud


def _banner_window(stop_items: List[int], last_item: int, passed: int) -> Tuple[int, int]:
    """(first, last) banner item shown with `passed` stop-bys left behind; `stop_items`: the stop-bys' items."""
    first = stop_items[passed - 1] if passed else 0
    return first, stop_items[passed] if passed < len(stop_items) else last_item


def _quiet_card(lm: Dict) -> Dict:
    """Extra arguments for a stop-by (or closed place) with nothing to tell: its photo pops up as a card and fades,
    never fullscreen, the way a normal stop with no narration already behaves. Its leg is still cut."""
    if not lm.get("quiet"):
        return {}
    return {"pip_only": True, "hold_seconds": float(lm.get("freeze_seconds") or tuning.POPUP_MIN_DISPLAY_SECONDS)}


@dataclass
class Followers:
    """The leg's follow-up cards and what showing them touches. A camera here is (lon, lat, zoom): the walk's own
    moves between stretches, so each call is told where it is now."""

    clip: LegClip
    landmarks: Optional[List[Dict]]
    pitch: float
    themed: Optional[ThemedLegHud]
    bottom_reserve_px: float
    banner_items: list
    banner_stop_items: List[int]
    walk: WalkState
    hud: LegHud
    remaining_km: pd.Series
    voice: VoiceClock
    frame_state: dict
    cut: Callable
    ring: Callable[..., None]

    def __post_init__(self) -> None:
        self.cards = [
            lm for lm in (self.landmarks or [])
            if lm.get("connect_to_route") and lm.get("popup_image") and lm.get("pops_after") is not None
        ]

    def any_after(self, after) -> bool:
        return any(lm.get("pops_after") == after for lm in self.cards)

    async def _ease_view(self, frm, to, seconds: float) -> None:
        """Flies the camera from view `frm` to `to` ((lon, lat, zoom)), pulling out a little on the way."""
        page, fps = self.clip.page, self.clip.fps
        n = max(1, int(seconds * fps))
        dip = min(1.0, abs(to[2] - frm[2]) + 0.5)
        for i in range(n):
            t = _ease_in_out_cubic((i + 1) / n)
            lon, lat, zoom = (a + (b - a) * t for a, b in zip(frm, to))
            zoom -= dip * math.sin(math.pi * t)
            await page.evaluate(
                f"window.deckgl && window.deckgl.setProps({{viewState: {{longitude: {lon}, latitude: {lat}, "
                f"zoom: {zoom}, pitch: {self.pitch}, bearing: 0, transitionDuration: 0}}}})"
            )
            await page.wait_for_timeout(30)
            await self.clip.write_frame(await page.screenshot(**_FRAME_SHOT))

    async def _banner_to(self, label) -> None:
        """The next-stop card turns to the stop-by popping up without a walk to it (a place the card does not list,
        a closed one, changes nothing)."""
        items, stops = self.banner_items, self.banner_stop_items
        k = next((n for n, i in enumerate(stops) if items[i][0] == label), None)
        if k is None:
            return
        first, last = _banner_window(stops, len(items) - 1, k)
        self.walk.passed = k
        self.hud.themed_now.update(window=(first, last))
        await self.clip.page.evaluate(f"() => {{ if (window.__chainWindow) window.__chainWindow({first}, {last}); }}")
        if self.themed:
            await self.hud.show_themed(float(self.remaining_km.iloc[self.hud.themed_now["index"]]) * 1000.0, False)

    async def play(self, after: str, tag, camera) -> None:
        clip, output_size = self.clip, self.clip.output_size
        group = [lm for lm in self.cards if lm.get("pops_after") == after]
        view = camera
        top, bottom = _leg_bands(self.themed, output_size, self.bottom_reserve_px)
        # A stop-by off the locked frame: fly over to show it and its stop, then back to the route.
        if any(
            lm.get("lat") is not None
            and _off_screen(lm["lon"], lm["lat"], camera, self.pitch, output_size, (top, bottom))
            for lm in group
        ):
            anchor = next(
                (a for a in self.cards + list(self.landmarks or []) if after and a.get("waypoint_id") == after), None)
            here = (anchor["lon"], anchor["lat"]) if anchor else (
                clip.smooth_df["lon"].iloc[0], clip.smooth_df["lat"].iloc[0])
            pts = [here] + [(lm["lon"], lm["lat"]) for lm in group if lm.get("lat") is not None]
            view = _fit_view_for_path(
                [p[0] for p in pts], [p[1] for p in pts], output_size, padding_frac=0.2, pitch=self.pitch,
                top_margin_px=top, bottom_margin_px=bottom,
            )
            view = (view[0], view[1], min(view[2], camera[2] + 1.0))
            await self._ease_view(camera, view, tuning.STOPBY_CAMERA_MOVE_SECONDS)
        for k, lm in enumerate(group):
            wait_s = float(lm.get("wait_seconds") or 0.0)
            cuts_before = self.frame_state["cuts"]
            await self._banner_to(lm.get("label"))
            if lm.get("quiet") and lm.get("lat") is not None:
                self.ring(lm["lon"], lm["lat"], bool(lm.get("inaccessible")), view)
            await _play_stopby_photo_pause(
                clip.page, clip.write_frame, self.cut, clip.fps, clip.html_dir, clip.port,
                lm, *view, output_size, f"{tag}_{k}",
                pitch=self.pitch,
                **_quiet_card(lm),
                small_hold_seconds=self.voice.card_hold(
                    wait_s if wait_s > 0 else None, lm.get("narration_audio_seconds")),
            )
            if self.frame_state["cuts"] > cuts_before:
                await self.voice.open_piece()
        if view != camera:
            await self._ease_view(view, camera, tuning.STOPBY_CAMERA_MOVE_SECONDS)
