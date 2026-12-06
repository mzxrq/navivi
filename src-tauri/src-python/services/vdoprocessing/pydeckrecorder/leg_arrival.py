"""A walking leg's ending: the countdown on 0, the destination photo, and the pull back out."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from services import tuning
from services.projectfiles import write_json_atomic

from .leg_camera import _ease_in_out_cubic, _project_lonlat_to_px, _recenter_view_for_target_px
from .leg_photo_card import LegClip, play_leg_photo_card
from .popupsequence import _wait_for_paint
from .stopby_pause import _FRAME_SHOT


@dataclass
class Arrival:
    """What the ending needs from the walk that just finished."""

    camera: tuple  # (lon, lat, zoom, pitch) locked on the whole leg
    topdown_zoom: float
    last_png_bytes: bytes
    dest: tuple  # (lat, lon), either may be None
    popup_image: Optional[str]
    popup_freeze_seconds: Optional[float]
    popup_narration_seconds: Optional[float]
    image_display: str
    hold_seconds: float
    photo_hold_seconds: Optional[float]
    wait_seconds: Optional[float]
    topdown_transition_seconds: float
    end_view_path: Optional[str]
    ripple_dest: bool
    hud_minutes: str
    set_hud_card: Callable[..., Awaitable[None]]
    ring: Callable[..., None]
    card_hold: Callable[..., Any]


async def _pull_out(
    topdown_zoom, page, fps, smooth_df, _write_frame, locked_lon, locked_lat, locked_zoom, follow_pitch,
    outro_frames,
):
    """The reverse of the opening: eases back out to a top-down shot of the destination."""
    if outro_frames > 0:
        last_row = smooth_df.iloc[-1]
        for i in range(outro_frames):
            t = _ease_in_out_cubic((i + 1) / outro_frames)
            zoom = locked_zoom + (topdown_zoom - locked_zoom) * t
            pitch = follow_pitch * (1.0 - t)
            bearing = 0.0
            lon = locked_lon + (last_row["lon"] - locked_lon) * t
            lat = locked_lat + (last_row["lat"] - locked_lat) * t
            js = f"""
            if (window.deckgl) {{
                window.deckgl.setProps({{
                    viewState: {{
                        longitude: {lon}, latitude: {lat},
                        zoom: {zoom}, pitch: {pitch}, bearing: {bearing},
                        transitionDuration: 0
                    }}
                }});
            }}
            """
            await page.evaluate(js)
            await page.wait_for_timeout(50)
            png_bytes = await page.screenshot(**_FRAME_SHOT)
            await _write_frame(png_bytes)

        # Same tile warm-up problem as the intro's, mirrored:
        # the outro just swept zoom all the way down to
        # `topdown_zoom` in <2s, so give Mapbox a real beat
        # to finish loading those low-zoom tiles before the
        # clip ends on this frame (it's also what the NEXT
        # leg's own intro warm-up starts from, visually).
        await page.wait_for_timeout(400)
        final_topdown_png = await page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(0.3 * fps))):
            await _write_frame(final_topdown_png)


async def _arrived_frame(clip: LegClip, arrival: Arrival) -> bytes:
    """The walk's end on screen, walker cleared and countdown on 0."""
    page = clip.page
    dest_lat, dest_lon = arrival.dest
    _set_hud_card, hud_minutes = arrival.set_hud_card, arrival.hud_minutes

    # The countdown ends on 0 and holds there. It used to swap in the leg's own total here ("the
    # walk you just did"), but under the same label as the countdown it read as the counter
    # jumping back to the start (2026-11-21).
    total_m, total_min, total_dist_text = 0.0, 0, "0 m"
    await page.evaluate(
        """([distText, minText]) => {
            if (window.deckgl) {
                const staticLayers = (window.deckgl.props.layers || [])
                    .filter(l => !['walker-halo', 'walker-dot'].includes(l.id));
                window.deckgl.setProps({ layers: staticLayers });
            }
            const timeEl = document.getElementById('hud-time');
            if (timeEl) timeEl.textContent = minText;
            const distEl = document.getElementById('hud-dist');
            if (distEl) distEl.textContent = distText;
        }""",
        [total_dist_text, hud_minutes.format(n=total_min)],
    )
    await _set_hud_card(total_m, total_min, arrived=True)
    await _wait_for_paint(page)
    last_png_bytes = await page.screenshot(**_FRAME_SHOT)
    if arrival.ripple_dest and dest_lat is not None and dest_lon is not None:
        arrival.ring(dest_lon, dest_lat)
    return last_png_bytes


async def _arrival_photo(clip: LegClip, arrival: Arrival) -> tuple:
    """Recentres on the destination pin and plays its photo. Returns (cut_on_arrival, lon, lat): whether the
    clip ends on the photo, and where the camera is now."""
    page, fps, output_size, _write_frame = clip.page, clip.fps, clip.output_size, clip.write_frame
    locked_lon, locked_lat, locked_zoom, follow_pitch = arrival.camera
    dest_lat, dest_lon = arrival.dest
    dest_popup_image, dest_popup_freeze_seconds = arrival.popup_image, arrival.popup_freeze_seconds
    dest_popup_narration_seconds, dest_image_display = arrival.popup_narration_seconds, arrival.image_display
    arrival_photo_hold_seconds, arrival_wait_seconds = arrival.photo_hold_seconds, arrival.wait_seconds
    _card_hold = arrival.card_hold

    # Slide the camera so the destination pin lands at a fixed screen spot (centered,
    # a bit below middle) instead of wherever the whole-leg locked frame left it --
    # that guarantees the popup card growing above the pin, and the pin's own name
    # pill below it, always have room, regardless of which way this leg ran.
    target_px = (
        tuning.ARRIVAL_RECENTER_TARGET_FRAC[0] * output_size[0],
        tuning.ARRIVAL_RECENTER_TARGET_FRAC[1] * output_size[1],
    )
    new_lon, new_lat = _recenter_view_for_target_px(
        dest_lon, dest_lat, target_px, locked_lon, locked_lat, locked_zoom, output_size,
    )
    pan_frames = max(1, int(tuning.ARRIVAL_RECENTER_SECONDS * fps))
    for i in range(pan_frames):
        t = _ease_in_out_cubic((i + 1) / pan_frames)
        pan_lon = locked_lon + (new_lon - locked_lon) * t
        pan_lat = locked_lat + (new_lat - locked_lat) * t
        await page.evaluate(
            f"""() => {{
                if (window.deckgl) {{
                    window.deckgl.setProps({{
                        viewState: {{
                            longitude: {pan_lon}, latitude: {pan_lat},
                            zoom: {locked_zoom}, pitch: {follow_pitch}, bearing: 0,
                            transitionDuration: 0
                        }}
                    }});
                }}
            }}"""
        )
        await _wait_for_paint(page)
        last_png_bytes = await page.screenshot(**_FRAME_SHOT)
        await _write_frame(last_png_bytes)
    locked_lon, locked_lat = new_lon, new_lat

    arrival_marker_px = _project_lonlat_to_px(
        dest_lon, dest_lat, locked_lon, locked_lat, locked_zoom,
        output_size, pitch=follow_pitch,
    )
    cut_on_arrival = await play_leg_photo_card(
        clip,
        dest_popup_image, dest_popup_freeze_seconds,
        "dest_arrival", marker_px=arrival_marker_px, grow=True,
        cut_after=True, quick=True,
        small_hold_seconds=_card_hold(
            None if arrival_wait_seconds is None
            else max(0.0, arrival_wait_seconds - tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS),
            dest_popup_narration_seconds,
        ),
        pip_end=dest_image_display == "pip",
        # The camera was just recentered above so the plain "directly above the pin"
        # spot always has room -- prefer_top keeps it there instead of letting
        # `_clear_card_spot`'s route-avoidance nudge it off to a side over a few
        # covered route pixels, while still dodging real HUD chrome if it ever has to.
        view=(locked_lon, locked_lat, locked_zoom, follow_pitch), prefer_top=True,
        hold_seconds=(
            arrival_photo_hold_seconds
            if arrival_photo_hold_seconds is not None
            else tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS
        ),
    )
    return cut_on_arrival, locked_lon, locked_lat


async def play_arrival(clip: LegClip, arrival: Arrival) -> None:
    """Holds the arrived frame (banner and marker on screen) so a viewer has time to register where this is,
    instead of cutting away the instant the walker reaches the destination. The walker's halo and dot sit on top of
    the destination pin and are bigger than it, so they are cleared first to let the pin read."""
    page, fps = clip.page, clip.fps
    smooth_df, end_card, _write_frame = clip.smooth_df, clip.end_card, clip.write_frame
    locked_lon, locked_lat, locked_zoom, follow_pitch = arrival.camera
    dest_lat, dest_lon = arrival.dest
    topdown_zoom = arrival.topdown_zoom
    dest_popup_image = arrival.popup_image
    arrival_hold_seconds = arrival.hold_seconds
    arrival_wait_seconds, topdown_transition_seconds = arrival.wait_seconds, arrival.topdown_transition_seconds
    end_view_path = arrival.end_view_path

    last_png_bytes = await _arrived_frame(clip, arrival)

    # Brief hold on this plain arrived frame before the
    # photo takes over -- without it, the clip cuts straight
    # from "still walking" to "photo popping in" the instant
    # the walker stops, with no beat to register arrival.
    if dest_popup_image:
        # The arrived map holds for the freeze, then the small
        # photo card pops up and waits for the rest of the voice
        # (small_hold_seconds below, shortened by the freeze so
        # the clip's length doesn't change).
        pre_popup_hold_frames = int(tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS * fps)
        for _ in range(pre_popup_hold_frames):
            await _write_frame(last_png_bytes)

    # EVERY leg's own destination photo plays here, RIGHT as
    # the walker arrives (before the plain hold below),
    # anchoring its leader line to the destination pin's real
    # on-screen position under the now-locked camera (unlike
    # at the opening, where the topdown-to-locked transition
    # is still animating) -- not just leg 0's. cut_after=True:
    # no fade-out, no outro
    # afterward -- the clip ends right on the fullscreen
    # arrival photo, a hard cut instead of fading back to
    # the map first. Skipped (falls back to a plain hold +
    # the normal outro) only when this leg's destination has
    # no popup photo at all.
    cut_on_arrival = False
    if dest_popup_image:
        cut_on_arrival, locked_lon, locked_lat = await _arrival_photo(clip, arrival)
    else:
        hold_frames = max(0, int(
            (arrival_wait_seconds if arrival_wait_seconds is not None
             else arrival_hold_seconds) * fps
        ))
        for _ in range(hold_frames):
            await _write_frame(last_png_bytes)
    if end_view_path:
        # The camera this clip ends on: the next leg opens on it, so the cut can't be seen.
        write_json_atomic(Path(end_view_path), {
            "lon": locked_lon, "lat": locked_lat, "zoom": locked_zoom, "pitch": follow_pitch,
            **({"card": {**end_card, "lonlat": [dest_lon, dest_lat]}} if end_card else {}),
        })

    # Outro: the reverse of the intro above -- eases the
    # locked whole-leg framing back OUT to the same top-down
    # establishing shot (pitch 0, north-up, zoomed out,
    # centered exactly on the destination marker) so this
    # clip ENDS on an overview shot, and the next leg's clip
    # (see intro block) starts on its own overview shot and
    # descends back in -- cutting the two together reads as
    # the camera changing focus to a new stretch of road.
    # Skipped entirely when the arrival photo just cut the
    # clip -- there's nothing left to ease back out FROM,
    # the fullscreen photo was already the last frame.
    # None either when the next leg carries on from this camera (end_view_path).
    outro_frames = (
        0 if cut_on_arrival or end_view_path else max(0, int(topdown_transition_seconds * fps))
    )
    await _pull_out(
        topdown_zoom, page, fps, smooth_df, _write_frame, locked_lon, locked_lat, locked_zoom, follow_pitch,
        outro_frames,
    )
