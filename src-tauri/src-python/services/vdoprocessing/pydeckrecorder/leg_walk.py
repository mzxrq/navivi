"""The walk itself: one frame per step of the walker, pausing on stop-bys and cards, with the camera hopping to the
next stretch after a stop-by. The opening comes before it and the arrival after (pedestrian._record_leg)."""

from __future__ import annotations

import bisect
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from services import tuning
from services.logger.progress import tracker

from .common import logger
from .leg_camera import _close_stopby_view, _fit_view_for_path, _framed_points, _glide, _piece_glide, _view_keeping_pin
from .leg_followers import Followers, _banner_window, _quiet_card
from .leg_hud import _hud_text, _remaining_minutes
from .leg_photo_card import LegClip
from .leg_triggers import plan_triggers
from .leg_view import _leg_bands, _off_screen
from .leg_voice import VoiceClock
from .leg_walk_hud import LegHud
from .leg_walk_state import WalkState
from .popupsequence import _wait_for_paint
from .recorder import _route_gradient_feature, _route_linestring_feature
from .stopby_pause import _FRAME_SHOT, _play_stopby_photo_pause
from .themed_leg import ThemedLegHud


def _stops_passed(banner_pass: List[int], index: int) -> int:
    """How many stop-bys the walk has left behind at frame `index`; `banner_pass`: the frame that reaches each. On
    that frame (and while its photo holds the walk there) the next-stop card still names it."""
    return bisect.bisect_left(banner_pass, index)


@dataclass
class Walker:
    """What the walk needs of its leg. Where the camera is now, and what the frames share, is in `state`."""

    clip: LegClip
    state: WalkState
    hud: LegHud
    voice: VoiceClock
    followers: Followers
    frame_state: dict
    cut: Callable
    ring: Callable[..., None]
    df_raw: pd.DataFrame
    remaining_km: pd.Series
    leg_dist_km: Optional[List[float]]
    total_leg_km: Optional[float]
    travel_speed_kmh: float
    arrive_threshold_m: float
    line_thickness: int
    walker_color: list
    segment_colors: Optional[List[List[int]]]
    mode_hud: dict
    hud_labels: dict
    dest_label: str
    dest: tuple  # (lat, lon), either may be None
    pitch: float
    themed: Optional[ThemedLegHud]
    bottom_reserve_px: float
    landmarks: Optional[List[Dict]]
    banner_items: list
    banner_stop_items: List[int]
    stopby_frames_ok: bool
    stopby_chain: Optional[List[List[Any]]]
    wait_spots: List
    prior_trail: Optional[List[List[float]]]

    def __post_init__(self) -> None:
        smooth_df, walk = self.clip.smooth_df, self.state
        self.zoomed_at_start = False
        self.zoom_views: List[tuple] = []  # camera moves still to play, one per walking frame
        self.all_trail_points = self.df_raw[["lon", "lat"]].values.tolist()

        # Connected stop-by photo pauses (see render_residential_leg_
        # pydeck's `landmarks` docstring): a merged-in stop-by with
        # "connectToRoute" true AND its own photo gets a full
        # fullscreen-pause moment the instant the walker reaches it,
        # not just the plain static dot every other landmark gets.
        # Triggered on whichever walking-loop frame's own position
        # lands closest to that stop-by's coordinates.
        self.stopby_triggers, self.pip_triggers, self.wait_triggers, self.timed_views = plan_triggers(
            self.landmarks, smooth_df, self.wait_spots, self.clip.fps)

        # Every trigger index on this leg, connected or not, in
        # order. A pip popup now keeps the walker moving through
        # real path frames while its card is up (see
        # `_play_stopby_photo_pause`'s pip_only branch) -- with two
        # trigger points close together (an unconnected landmark
        # sitting right before a connected stop-by, say), that walk-
        # through could otherwise land PAST the next trigger's own
        # index before the outer loop ever checks it, silently
        # skipping that stop-by's pause/cut entirely. Passed to the
        # pip call below as a hard ceiling so it never advances past
        # whatever comes next.
        self.all_trigger_indices = sorted(
            set(self.stopby_triggers) | set(self.pip_triggers) | set(self.wait_triggers))
        self.route_lonlat = list(zip(smooth_df["lon"], smooth_df["lat"]))
        # cards keep off the line already walked too
        self.route_lonlat += [(p[1], p[0]) for p in self.prior_trail or []]

        # remaining_km's own total (its value at frame 0, before any
        # distance has been walked) -- the SMOOTH path's cumulative
        # length, which is not necessarily equal to total_leg_km (the
        # RAW polyline's length): linearly resampling lon/lat between
        # sparse raw points cuts corners on any sharp turn or loop,
        # shortening (or occasionally lengthening) the smooth path
        # relative to the raw one. On a leg with a tight loop (like a
        # small-island stop-by circuit) that gap can be large enough
        # that subtracting a SMOOTH remaining-distance from the RAW
        # total below would land on the wrong raw point entirely --
        # exactly where bisect crosses the loop's densely-packed raw
        # points, a small km error jumps `n_pts` by a visible chunk,
        # reading as the blue trail blinking ahead of (or behind) the
        # walker dot right at the loop.
        self.smooth_total_km = float(self.remaining_km.iloc[0]) if len(self.remaining_km) else 0.0
        self.frame_total = len(smooth_df)

        # The frame where the walker is nearest each stop-by (never before the one ahead of it): the banner
        # moves on to the next stretch from there. [] = no switching.
        if self.banner_stop_items and self.stopby_frames_ok:
            for s in self.stopby_chain:
                near = int(((smooth_df["lat"] - s[2]) ** 2 + (smooth_df["lon"] - s[3]) ** 2).to_numpy().argmin())
                walk.banner_pass.append(max(near, walk.banner_pass[-1] if walk.banner_pass else 0))

        # {frame: places with nothing to tell the walker is nearest there}; one popping up without a walk
        # to it rings as its card does (leg_followers.py).
        for lm in self.landmarks or []:
            if lm.get("quiet") and lm.get("pops_after") is None and lm.get("lat") is not None:
                near = ((smooth_df["lat"] - lm["lat"]) ** 2 + (smooth_df["lon"] - lm["lon"]) ** 2)
                walk.ring_at.setdefault(int(near.to_numpy().argmin()), []).append(lm)

    async def draw_frame(self, index: int):
        """Draws/writes exactly one walking frame at `index` and
        returns its PNG bytes, or None if ffmpeg crashed (sets
        `state.crashed` too). Its own method so a pip popup's own
        advance-while-showing-the-card beat (see
        `_play_stopby_photo_pause`) can call this too, instead of
        freezing the walker."""
        walk, hud, page = self.state, self.hud, self.clip.page
        row_df, leg_dist_km, segment_colors = self.clip.smooth_df, self.leg_dist_km, self.segment_colors
        walker_color, smooth_total_km = self.walker_color, self.smooth_total_km
        for at in [at for at in walk.ring_at if at <= index]:
            for lm in walk.ring_at.pop(at):
                self.ring(lm["lon"], lm["lat"], bool(lm.get("inaccessible")))
        hud.themed_now["index"] = index
        hud.themed_now["seconds"] = self.frame_state["count"] / self.clip.fps  # a banner's "anim"
        row = row_df.iloc[index]
        rem_km = float(self.remaining_km.iloc[index])
        # Trail must end exactly where the walker dot actually is
        # -- picking raw points by ANIMATION-FRAME fraction (the
        # old `index / total_frames` approach) assumes frames and
        # raw route points advance in lockstep, which they don't
        # (smooth_df is a separately time-based resampling), so
        # the blue trail could visibly run ahead of or behind the
        # dot. Selecting raw points by actual DISTANCE traveled
        # so far, then appending the dot's own real position as
        # the trail's final vertex, keeps the two in exact sync --
        # but only once that traveled distance is expressed as a
        # FRACTION of the smooth path's own total and rescaled
        # onto the raw path's total (see smooth_total_km above),
        # rather than mixed directly across the two different
        # length scales.
        traveled_frac = max(0.0, min(1.0, 1.0 - rem_km / smooth_total_km)) if smooth_total_km > 0 else 0.0
        traveled_km = traveled_frac * (self.total_leg_km or 0.0)
        n_pts = bisect.bisect_right(leg_dist_km, traveled_km) if leg_dist_km else 0
        active_trail = self.all_trail_points[:n_pts] + [[row["lon"], row["lat"]]]
        trail_geojson = json.dumps(
            _route_gradient_feature(active_trail, [c[:3] + [255] for c in segment_colors])
            if segment_colors else _route_linestring_feature(active_trail, line_color=walker_color)
        ) if len(active_trail) >= 2 else json.dumps({"type": "FeatureCollection", "features": []})
        walker_json = json.dumps([{"lon": row["lon"], "lat": row["lat"]}])
        c_trail = json.dumps(walker_color)
        c_glow = json.dumps(walker_color + [90])

        rem_m = rem_km * 1000.0
        rem_min = _remaining_minutes(rem_m, rem_km, self.travel_speed_kmh)
        banner_text, dist_text = _hud_text(
            self.dest_label, rem_m, self.arrive_threshold_m, mode=self.mode_hud["mode"], labels=self.hud_labels
        )
        camera_js = ""
        if self.zoom_views:
            walk.camera = self.zoom_views.pop(0)
            lon, lat, zoom = walk.camera
            camera_js = ("if (window.deckgl) window.deckgl.setProps({viewState: {"
                         f"longitude: {lon}, latitude: {lat}, zoom: {zoom}, pitch: {self.pitch}, "
                         "bearing: 0.0, transitionDuration: 0}});")
        stretch_js = ""
        if walk.banner_pass:
            passed = _stops_passed(walk.banner_pass, index)
            if passed != walk.passed:
                walk.passed = passed
                first, last = _banner_window(self.banner_stop_items, len(self.banner_items) - 1, passed)
                stretch_js = f"if (window.__chainWindow) window.__chainWindow({first}, {last});"
                hud.themed_now.update(window=(first, last))
        js = f"""
        {camera_js}
        {stretch_js}
        if (window.deckgl) {{
            const currentLayers = window.deckgl.props.layers || [];
            const afterRemoval = currentLayers.filter(l => !['walker-trail', 'walker-dot', 'walker-halo'].includes(l.id));
            // Pins/dots redrawn above the route line, and name
            // pills above THOSE -- otherwise whichever line/dot
            // layer happens to be re-appended after them each
            // frame would paint straight over them.
            const labelLayers = afterRemoval.filter(l => l.id.includes('label'));
            const pinLayers = afterRemoval.filter(l => !l.id.includes('label') && (l.id.includes('pin') || l.id.includes('dots')));
            const staticLayers = afterRemoval.filter(l => !l.id.includes('label') && !l.id.includes('pin') && !l.id.includes('dots'));
            const newTrail = new deck.GeoJsonLayer({{
                id: 'walker-trail', data: {trail_geojson},
                stroked: true, filled: false, getLineColor: d => d.properties.line_color,
                lineWidthScale: 1, lineWidthMinPixels: {self.line_thickness}
            }});
            const newHalo = new deck.ScatterplotLayer({{
                id: 'walker-halo', data: {walker_json},
                getPosition: d => [d.lon, d.lat], getFillColor: {c_glow},
                getRadius: 6, radiusMinPixels: 26
            }});
            const newDot = new deck.ScatterplotLayer({{
                id: 'walker-dot', data: {walker_json},
                getPosition: d => [d.lon, d.lat], getFillColor: [255, 255, 255, 255],
                getLineColor: {c_trail}, stroked: true, lineWidthMinPixels: 4,
                getRadius: 2, radiusMinPixels: 12
            }});
            // Camera is locked for the whole leg (see the intro's
            // zoom-in above) -- no viewState here, so deck.gl just
            // keeps whatever view the intro left it at instead of
            // re-centering on the walker every frame.
            window.deckgl.setProps({{
                layers: [...staticLayers, newTrail, newHalo, newDot, ...pinLayers, ...labelLayers]
            }});
            document.getElementById('hud-banner-text').textContent = {json.dumps(banner_text)};
            document.getElementById('hud-time').textContent = {json.dumps(self.hud_labels["hud_minutes"].format(n=rem_min))};
            document.getElementById('hud-dist').textContent = {json.dumps(dist_text)};
            {hud.needle_js(index)}
        }}
        """
        await page.evaluate(js)
        await hud.set_card(rem_m, rem_min)
        await _wait_for_paint(page)
        png_bytes = await page.screenshot(**_FRAME_SHOT)
        try:
            await self.clip.write_frame(png_bytes)
        except Exception as e:
            logger.error(f"[ERROR] FFmpeg crashed: {e}")
            walk.crashed = True
            return None
        return png_bytes

    async def _pause(self, lm: Dict, index: int, **kwargs):
        """A place's photo moment on the camera as it is now (stopby_pause.py)."""
        clip = self.clip
        return await _play_stopby_photo_pause(
            clip.page, clip.write_frame, self.cut, clip.fps, clip.html_dir, clip.port,
            lm, *self.state.camera, clip.output_size, index, pitch=self.pitch, **kwargs)

    async def _stop_at(self, stopby_lm: Dict, index: int) -> None:
        """A connected stop-by: its photo, the cards that pop up after it, then the hop to the next stretch."""
        voice, followers, frame_state = self.voice, self.followers, self.frame_state
        # Arrived early: the walker stands here, with the small
        # photo card up, until this piece's narration is done;
        # then the card grows to fullscreen.
        # (the small photo card is up while it waits)
        wait_s = float(stopby_lm.get("wait_seconds") or 0.0)
        cuts_before = frame_state["cuts"]
        await self._pause(
            stopby_lm, index,
            **_quiet_card(stopby_lm),
            small_hold_seconds=voice.card_hold(
                wait_s if wait_s > 0 else None, stopby_lm.get("narration_audio_seconds"),
            ),
        )
        if followers.any_after(stopby_lm.get("waypoint_id")):
            if frame_state["cuts"] > cuts_before:
                await voice.open_piece()
            await followers.play(stopby_lm.get("waypoint_id"), index, self.state.camera)

        # Glide to the NEXT segment's framing for the new clip.
        # (the piece's opening - photo beat and hop - is measured
        # below, once the hop is done, as this piece's voice delay)
        await self._hop_to_next_stretch(index)

        if frame_state["cuts"] > cuts_before:
            await voice.open_piece()

    def _close_view(self, index: int):
        """The zoom-in for the stop-bys coming up after walking frame `index`, or None."""
        ahead = [self.stopby_triggers[k] for k in sorted(self.stopby_triggers) if k > index]
        if not ahead:
            return None
        row = self.clip.smooth_df.iloc[index]
        here = int(((self.df_raw["lat"] - row["lat"]) ** 2 + (self.df_raw["lon"] - row["lon"]) ** 2).to_numpy().argmin())
        output_size = self.clip.output_size
        return _close_stopby_view(self.df_raw, here, ahead, self.state.camera, output_size, self.pitch,
                                  _leg_bands(self.themed, output_size, self.bottom_reserve_px))

    async def zoom_in_while_waiting(self, frames: int) -> bool:
        """Plays the start's zoom-in over the `frames` the walker waits for {start}. False: nothing was written."""
        fps = int(self.clip.fps)
        close = self._close_view(0) if frames >= fps // 2 else None
        if not close:
            return False
        glide = _glide(self.state.camera, close, min(frames, fps))
        await self._play_views(glide)
        for _ in range(frames - len(glide)):
            await self.clip.write_frame(self.frame_state["last"])
        self.zoomed_at_start = True
        return True

    async def _hop_to_next_stretch(self, index: int) -> None:
        clip, df_raw, pitch, output_size = self.clip, self.df_raw, self.pitch, self.clip.output_size
        row = clip.smooth_df.iloc[index]
        dest_lat, dest_lon = self.dest
        future_indices = [k for k in self.stopby_triggers if k > index]
        if future_indices:
            next_lm = self.stopby_triggers[min(future_indices)]
            n_lat, n_lon = next_lm.get("lat"), next_lm.get("lon")
        else:
            n_lat, n_lon = dest_lat, dest_lon
        if n_lat is None or n_lon is None:
            return

        sq_dist_curr = (df_raw["lat"] - row["lat"]) ** 2 + (df_raw["lon"] - row["lon"]) ** 2
        curr_df_idx = int(sq_dist_curr.idxmin())
        sq_dist_next = (df_raw["lat"] - n_lat) ** 2 + (df_raw["lon"] - n_lon) ** 2
        next_df_idx = int(sq_dist_next.idxmin())

        next_fit_lons, next_fit_lats = _framed_points(df_raw, curr_df_idx, next_df_idx + 2, self.landmarks)
        # Only move when the next stretch doesn't already fit the current frame.
        camera = self.state.camera
        top, bottom = _leg_bands(self.themed, output_size, self.bottom_reserve_px)
        hop_frames = max(1, int(tuning.STOPBY_PIECE_HOP_SECONDS * clip.fps))
        if not (next_fit_lons and any(
            _off_screen(lo, la, camera, pitch, output_size, (top, bottom))
            for lo, la in zip(next_fit_lons, next_fit_lats)
        )):
            close = self._close_view(index)
            if close:
                await self._play_views(_glide(camera, close, hop_frames))
            return
        new_lon, new_lat, new_zoom = _fit_view_for_path(
            next_fit_lons, next_fit_lats, output_size,
            padding_frac=tuning.LEG_FRAME_PADDING, pitch=pitch,
            bottom_margin_px=bottom, top_margin_px=top,
        )
        # Lock max zoom to prevent zooming in too much on short segments
        new_zoom = min(new_zoom, tuning.LEG_FRAME_MAX_ZOOM)
        new_lon, new_lat, new_zoom = _view_keeping_pin(
            (new_lon, new_lat, new_zoom), next_fit_lons, next_fit_lats, (dest_lon, dest_lat),
            output_size, pitch=pitch, padding_frac=tuning.LEG_FRAME_PADDING,
            bottom_margin_px=bottom, top_margin_px=top,
        )

        await self._play_views(_piece_glide(camera, (new_lon, new_lat, new_zoom), hop_frames))

    async def _play_views(self, views: list) -> None:
        clip, pitch = self.clip, self.pitch
        self.zoom_views = []
        for pan_lon, pan_lat, pan_zoom in views:
            js_hop = f"""
            if (window.deckgl) {{
                window.deckgl.setProps({{
                    viewState: {{
                        longitude: {pan_lon}, latitude: {pan_lat},
                        zoom: {pan_zoom}, pitch: {pitch}, bearing: 0.0,
                        transitionDuration: 0
                    }}
                }});
            }}"""
            await clip.page.evaluate(js_hop)
            await _wait_for_paint(clip.page)
            await clip.write_frame(await clip.page.screenshot(**_FRAME_SHOT))

        self.state.camera = views[-1]

    async def run(self) -> None:
        """Walks the leg from its first frame to its last."""
        walk, voice, frame_state, fps = self.state, self.voice, self.frame_state, self.clip.fps
        frame_total, timed_views = self.frame_total, self.timed_views
        index = 0
        while index < frame_total and not walk.crashed:
            png_bytes = await self.draw_frame(index)
            if png_bytes is None:
                break
            walk.last_png = png_bytes
            # Throttled (every 5 frames, not every single one) so
            # the CLI's live status line actually moves DURING a
            # leg's render instead of sitting frozen on whatever
            # static "rendering leg N" text route2vdo.py's own
            # per-leg tracker call left it on for the whole
            # multi-minute walk.
            if index % 5 == 0 or index == frame_total - 1:
                pct = int(100 * (index + 1) / frame_total) if frame_total else 100
                tracker.show(f"{self.dest_label}: walking frame {index + 1}/{frame_total} ({pct}%)")

            if index == 0:
                await self.followers.play("", "start", walk.camera)
                close = None if self.zoomed_at_start else self._close_view(0)
                if close:  # played over the walk's own frames, so the walker still arrives on the voice
                    first = min(self.stopby_triggers)
                    self.zoom_views = _glide(walk.camera, close, max(1, min(int(fps), first)))

            stopby_lm = self.stopby_triggers.get(index)
            if stopby_lm is not None:
                await self._stop_at(stopby_lm, index)

            while timed_views and timed_views[0]["piece"] < voice.piece:
                timed_views.pop(0)  # its piece is over before the voice got there
            if (
                timed_views and voice.start is not None and timed_views[0]["piece"] == voice.piece
                and (frame_state["count"] - voice.start) / fps >= timed_views[0]["show_seconds"]
            ):
                view_lm = timed_views.pop(0)
                index = await self._pause(
                    view_lm, index, pip_only=True,
                    advance_frame=self.draw_frame, frame_index=index + 1,
                    frame_total=next((k for k in self.all_trigger_indices if k > index), frame_total),
                    avoid_lonlat=self.route_lonlat,
                    hold_seconds=view_lm["hide_seconds"] - view_lm["show_seconds"],
                )
                continue

            wait_lm, wait_hold = self.wait_triggers.pop(index, (None, 0.0))
            if wait_lm is not None:
                # No advance_frame: the walker stands still while the voice talks about the view.
                await self._pause(
                    wait_lm, index, pip_only=True, avoid_lonlat=self.route_lonlat, hold_seconds=wait_hold)
                continue

            pip_lm = self.pip_triggers.get(index)
            if pip_lm is not None:
                # Unconnected landmark: no camera hop, and no leg cut unless it is a stop-by with a
                # narration piece of its own (a street photo is "passing" and never cuts) --
                # the walker keeps moving under the pip card itself
                # (see `_play_stopby_photo_pause`'s pip_only branch),
                # so it hands back whichever frame index it actually
                # got to instead of the one it started on. Capped at
                # the NEXT trigger's own index (see
                # `all_trigger_indices`) so a nearby stop-by right
                # after this pip never gets walked straight past.
                next_trigger = next(
                    (k for k in self.all_trigger_indices if k > index), frame_total
                )
                cuts_before = frame_state["cuts"]
                index = await self._pause(
                    pip_lm, index, pip_only=True,
                    advance_frame=self.draw_frame, frame_index=index + 1, frame_total=next_trigger,
                    avoid_lonlat=self.route_lonlat,
                )
                # It cut: this new piece needs its own voice delay, or the one beside it stays whatever
                # an earlier render left there (a stale sidecar made that piece's narration start late).
                if frame_state["cuts"] > cuts_before:
                    await voice.open_piece()
                continue

            index += 1

        # A voice-timed photo shows only while the walk is going: say which ones the walk ended before.
        for lm in timed_views:
            logger.warning("{view} photo '%s' is due %.1f s into the voice, after the walker arrives; not "
                           "shown. Move its {view} earlier.", lm.get("label") or "", lm["show_seconds"])
