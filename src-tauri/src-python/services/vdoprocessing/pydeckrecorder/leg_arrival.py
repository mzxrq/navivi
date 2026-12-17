# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/leg_arrival.md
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

        await page.wait_for_timeout(400)
        final_topdown_png = await page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(0.3 * fps))):
            await _write_frame(final_topdown_png)


async def _arrived_frame(clip: LegClip, arrival: Arrival) -> bytes:
    """The walk's end on screen, walker cleared and countdown on 0."""
    page = clip.page
    dest_lat, dest_lon = arrival.dest
    _set_hud_card, hud_minutes = arrival.set_hud_card, arrival.hud_minutes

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
    page, fps, output_size, _write_frame = clip.page, clip.fps, clip.output_size, clip.write_frame
    locked_lon, locked_lat, locked_zoom, follow_pitch = arrival.camera
    dest_lat, dest_lon = arrival.dest
    dest_popup_image, dest_popup_freeze_seconds = arrival.popup_image, arrival.popup_freeze_seconds
    dest_popup_narration_seconds, dest_image_display = arrival.popup_narration_seconds, arrival.image_display
    arrival_photo_hold_seconds, arrival_wait_seconds = arrival.photo_hold_seconds, arrival.wait_seconds
    _card_hold = arrival.card_hold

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
        view=(locked_lon, locked_lat, locked_zoom, follow_pitch), prefer_top=True,
        hold_seconds=(
            arrival_photo_hold_seconds
            if arrival_photo_hold_seconds is not None
            else tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS
        ),
    )
    return cut_on_arrival, locked_lon, locked_lat


async def play_arrival(clip: LegClip, arrival: Arrival) -> None:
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

    if dest_popup_image:
        pre_popup_hold_frames = int(tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS * fps)
        for _ in range(pre_popup_hold_frames):
            await _write_frame(last_png_bytes)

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

    outro_frames = (
        0 if cut_on_arrival or end_view_path else max(0, int(topdown_transition_seconds * fps))
    )
    await _pull_out(
        topdown_zoom, page, fps, smooth_df, _write_frame, locked_lon, locked_lat, locked_zoom, follow_pitch,
        outro_frames,
    )
