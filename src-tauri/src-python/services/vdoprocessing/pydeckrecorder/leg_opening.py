"""A walking leg's opening: the top-down establishing shot, the departure photos, and the pull in to the walk."""

from dataclasses import dataclass
from functools import partial
import json
import os
import shutil
from typing import Any, Awaitable, Callable, Dict, Optional

from services import tuning

from .leg_photo_card import LegClip, play_leg_photo_card
from .leg_view import _glide_view, _opening_marker_px, _pill_opacity, _prior_trail_opacity
from .popupsequence import _wait_for_paint
from .leg_camera import (
    _ease_in_out_cubic, _project_lonlat_to_px,
)
from .leg_hud import (
    _hud_text, _remaining_minutes,
)
from .stopby_pause import _FRAME_SHOT

@dataclass
class Opening:
    """What the opening needs from the leg being recorded."""

    camera: tuple  # (lon, lat, zoom, pitch) locked on the whole leg
    topdown_zoom: float
    frames: int  # the pull-in's length
    view: Optional[Dict]  # the camera the leg before ended on
    photo: bool
    start_image: Optional[str]
    start_freeze_seconds: Optional[float]
    dest_image: Optional[str]
    dest_freeze_seconds: Optional[float]
    name_pills: Optional[tuple]
    dest_label: str
    remaining_km: Any
    travel_speed_kmh: float
    arrive_threshold_m: float
    mode_hud: dict
    hud_labels: dict
    hud_minutes: str
    glow_color: Any
    trail_color: Any
    set_hud_card: Callable[..., Awaitable[None]]
    needle_js: Callable[[int], str]


async def _pull_in(
    hud_minutes, page, _write_frame, locked_lon, locked_lat, locked_zoom, follow_pitch, intro_frames, c_glow,
    c_trail, _set_hud_card, _needle_js, rem_m0, rem_min0, banner_text0, dist_text0, walker_json0, from_view,
    _departure_name_opacity, carried, _move_carried,
):
    """The eased descent from the opening view to the walk's camera, a frame at a time."""
    for i in range(intro_frames):
        t = _ease_in_out_cubic((i + 1) / intro_frames)
        pitch = from_view["pitch"] + (follow_pitch - from_view["pitch"]) * t
        bearing = 0.0
        lon, lat, zoom = _glide_view(
            (from_view["lon"], from_view["lat"], from_view["zoom"]),
            (locked_lon, locked_lat, locked_zoom), t)
        js = f"""
        if (window.deckgl) {{
            const currentLayers = window.deckgl.props.layers || [];
            // Pins/dots redrawn above the route line, and name
            // pills above THOSE -- otherwise whichever line/dot
            // layer happens to be re-appended after them each
            // frame would paint straight over them.
            const fade = l => l.id.startsWith('prior-trail') ? l.clone({{opacity: {_prior_trail_opacity(i, intro_frames)}}})
                : l.id === 'leg-start-label' ? l.clone({{opacity: {_departure_name_opacity(lon, lat, zoom, pitch)}}}) : l;
            const labelLayers = currentLayers.filter(l => l.id.includes('label')).map(fade);
            const pinLayers = currentLayers.filter(l => !l.id.includes('label') && (l.id.includes('pin') || l.id.includes('dots'))).map(fade);
            const staticLayers = currentLayers.filter(l => !['walker-trail', 'walker-dot', 'walker-halo'].includes(l.id) && !l.id.includes('label') && !l.id.includes('pin') && !l.id.includes('dots'))
                .map(fade);
            const newHalo = new deck.ScatterplotLayer({{
                id: 'walker-halo', data: {walker_json0},
                getPosition: d => [d.lon, d.lat], getFillColor: {c_glow},
                getRadius: 6, radiusMinPixels: 26
            }});
            const newDot = new deck.ScatterplotLayer({{
                id: 'walker-dot', data: {walker_json0},
                getPosition: d => [d.lon, d.lat], getFillColor: [255, 255, 255, 255],
                getLineColor: {c_trail}, stroked: true, lineWidthMinPixels: 4,
                getRadius: 2, radiusMinPixels: 12
            }});
            window.deckgl.setProps({{
                viewState: {{
                    longitude: {lon}, latitude: {lat},
                    zoom: {zoom}, pitch: {pitch}, bearing: {bearing},
                    transitionDuration: 0
                }},
                layers: [...staticLayers, newHalo, newDot, ...pinLayers, ...labelLayers]
            }});
            document.getElementById('hud-banner-text').textContent = {json.dumps(banner_text0)};
            document.getElementById('hud-time').textContent = {json.dumps(hud_minutes.format(n=rem_min0))};
            document.getElementById('hud-dist').textContent = {json.dumps(dist_text0)};
            {_needle_js(0)}
        }}
        """
        await page.evaluate(js)
        await _set_hud_card(rem_m0, rem_min0)
        if carried:
            await _move_carried(lon, lat, zoom, pitch)
        await page.wait_for_timeout(50)
        png_bytes = await page.screenshot(**_FRAME_SHOT)
        await _write_frame(png_bytes)


async def _departure_photo(
    opening_marker_px, _write_frame, from_view, clip, fps, opening_view, opening_photo, start_popup_image,
    start_popup_freeze_seconds, dest_popup_image, dest_popup_freeze_seconds, warm_png,
):
    """The opening photo: the departure's, else the destination's, else a short hold."""
    if not opening_photo or (not dest_popup_image and not start_popup_image):
        # From the previous leg's own last frame: one frame, no establishing hold.
        for _ in range(1 if opening_view else max(1, int(0.3 * fps))):
            await _write_frame(warm_png)
    elif start_popup_image:
        await play_leg_photo_card(clip, 
            start_popup_image, start_popup_freeze_seconds, "start", marker_px=opening_marker_px,
            view=(from_view["lon"], from_view["lat"], from_view["zoom"], from_view["pitch"]),
        )
    elif dest_popup_image:
        await play_leg_photo_card(clip, 
            dest_popup_image, dest_popup_freeze_seconds, "dest_opening", marker_px=opening_marker_px,
            view=(from_view["lon"], from_view["lat"], from_view["zoom"], from_view["pitch"]),
        )


async def _show_carried(page, html_dir, port, carried) -> None:
    """Puts the leg before's photo card and its leader back on the page, where that clip left them."""
    shutil.copy2(carried["image"], os.path.join(html_dir, "leg_photo_card_carried" + (os.path.splitext(carried["image"])[1] or ".jpg")))
    await page.evaluate(
        """([url, [left, top, w, h], [x1, y1], [x2, y2]]) => new Promise((resolve) => {
            const img = document.createElement('img');
            img.id = 'leg-carried-card';
            img.src = url;
            Object.assign(img.style, {
                position: 'fixed', zIndex: '999', left: left + 'px', top: top + 'px',  // under the HUD (1000): it slides past the banner
                width: w + 'px', height: h + 'px', objectFit: 'cover', borderRadius: '15px',
                boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
            });
            document.body.appendChild(img);
            const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            svg.id = 'leg-carried-leader';
            Object.assign(svg.style, { position: 'fixed', inset: '0', width: '100vw', height: '100vh', zIndex: '998', pointerEvents: 'none' });
            const line = document.createElementNS(svg.namespaceURI, 'line');
            line.id = 'leg-carried-line';
            Object.entries({ x1, y1, x2, y2, stroke: 'white', 'stroke-width': '3' }).forEach(([k, v]) => line.setAttribute(k, v));
            svg.appendChild(line);
            document.body.appendChild(svg);
            if (img.decode) { img.decode().then(resolve).catch(resolve); }
            else { img.onload = resolve; img.onerror = resolve; }
            setTimeout(resolve, 2000);
        })""",
        [f"http://127.0.0.1:{port}/leg_photo_card_carried" + (os.path.splitext(carried["image"])[1] or ".jpg"),
         carried["box"], carried["anchor"], carried["marker"]],
    )
    await _wait_for_paint(page)


async def _move_carried(page, carried, from_view, output_size, lon, lat, zoom, pitch) -> None:
    # The card keeps its place beside its pin while the map slides under it.
    x0, y0 = _project_lonlat_to_px(*carried["lonlat"], from_view["lon"], from_view["lat"], from_view["zoom"], output_size, pitch=from_view["pitch"])
    x1, y1 = _project_lonlat_to_px(*carried["lonlat"], lon, lat, zoom, output_size, pitch=pitch)
    await page.evaluate(
        """([dx, dy, [left, top], [ax, ay], [mx, my]]) => {
            const img = document.getElementById('leg-carried-card');
            if (img) { img.style.left = (left + dx) + 'px'; img.style.top = (top + dy) + 'px'; }
            const line = document.getElementById('leg-carried-line');
            if (line) {
                line.setAttribute('x1', ax + dx); line.setAttribute('y1', ay + dy);
                line.setAttribute('x2', mx + dx); line.setAttribute('y2', my + dy);
            }
        }""",
        [x1 - x0, y1 - y0, carried["box"][:2], carried["anchor"], carried["marker"]],
    )


async def _fade_carried(page, fps, _write_frame) -> None:
    # Slid into place: a short beat, then the card fades and the walk starts.
    hold_png = await page.screenshot(**_FRAME_SHOT)
    for _ in range(int(tuning.LEG_CARRIED_CARD_HOLD_SECONDS * fps)):
        await _write_frame(hold_png)
    fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
    for i in range(fade_frames):
        await page.evaluate(
            """(alpha) => {
                for (const id of ['leg-carried-card', 'leg-carried-leader']) {
                    const el = document.getElementById(id);
                    if (el) el.style.opacity = alpha;
                }
            }""",
            1.0 - (i + 1) / fade_frames,
        )
        await _write_frame(await page.screenshot(**_FRAME_SHOT))
    await page.evaluate(
        "() => ['leg-carried-card', 'leg-carried-leader'].forEach((id) => document.getElementById(id)?.remove())"
    )


async def play_opening(clip: LegClip, opening: Opening) -> None:
    page, fps, output_size, html_dir, port = clip.page, clip.fps, clip.output_size, clip.html_dir, clip.port
    smooth_df, _write_frame = clip.smooth_df, clip.write_frame
    locked_lon, locked_lat, locked_zoom, follow_pitch = opening.camera
    topdown_zoom = opening.topdown_zoom
    intro_frames = opening.frames
    opening_view = opening.view
    opening_photo = opening.photo
    start_popup_image = opening.start_image
    start_popup_freeze_seconds = opening.start_freeze_seconds
    dest_popup_image = opening.dest_image
    dest_popup_freeze_seconds = opening.dest_freeze_seconds
    name_pills = opening.name_pills
    dest_label = opening.dest_label
    remaining_km = opening.remaining_km
    travel_speed_kmh = opening.travel_speed_kmh
    arrive_threshold_m = opening.arrive_threshold_m
    mode_hud = opening.mode_hud
    hud_labels = opening.hud_labels
    hud_minutes = opening.hud_minutes
    c_glow = opening.glow_color
    c_trail = opening.trail_color
    _set_hud_card = opening.set_hud_card
    _needle_js = opening.needle_js

    first_row = smooth_df.iloc[0]
    rem_km0 = float(remaining_km.iloc[0])
    rem_m0 = rem_km0 * 1000.0
    rem_min0 = _remaining_minutes(rem_m0, rem_km0, travel_speed_kmh)
    banner_text0, dist_text0 = _hud_text(
        dest_label, rem_m0, arrive_threshold_m, mode=mode_hud["mode"], labels=hud_labels
    )
    walker_json0 = json.dumps([{"lon": first_row["lon"], "lat": first_row["lat"]}])

    # Warm-up: jump straight to the pure top-down frame (t=0)
    # and give Mapbox real time to fetch tiles at that much
    # lower zoom (`topdown_zoom` vs. the `follow_zoom` used
    # for the whole rest of the leg) before the eased
    # descent starts sweeping through the zoom range one
    # frame at a time -- without this, the per-frame 15ms
    # wait below isn't enough for new tiles to load mid-
    # sweep, and Mapbox paints whatever coarse placeholder
    # tile it already has (a flat, wrongly-scaled block)
    # for part of the transition. Held for a few frames so
    # it also reads as a brief top-down establishing shot.
    # A leg out of a return stop opens on the previous leg's last frame instead.
    from_view = opening_view or {
        "lon": first_row["lon"], "lat": first_row["lat"], "zoom": topdown_zoom, "pitch": 0.0,
    }
    def _departure_name_opacity(lon, lat, zoom, pitch) -> float:
        # Zoomed out, its pill would sit on the destination's (placed for the walk's own view).
        return _pill_opacity(*name_pills, (lon, lat, zoom, pitch), output_size) if name_pills else 1.0

    warm_opacity = _departure_name_opacity(
        from_view["lon"], from_view["lat"], from_view["zoom"], from_view["pitch"])
    warm_js = f"""
    if (window.deckgl) {{
        window.deckgl.setProps({{
            viewState: {{
                longitude: {from_view["lon"]}, latitude: {from_view["lat"]},
                zoom: {from_view["zoom"]}, pitch: {from_view["pitch"]}, bearing: 0,
                transitionDuration: 0
            }},
            layers: (window.deckgl.props.layers || []).map(
                l => l.id === 'leg-start-label' ? l.clone({{opacity: {warm_opacity}}}) : l)
        }});
    }}
    """
    await page.evaluate(warm_js)
    # The cards are up from the first frame: a cut from the leg before showed one frame without them.
    await _set_hud_card(rem_m0, rem_min0)
    # 500ms wasn't reliably enough here -- the deck.gl
    # canvas has ALSO just been sitting at its own INITIAL
    # viewState (locked_zoom, a much tighter street-level
    # framing -- see render_residential_leg_pydeck's own
    # `view_state` construction) since page load, so this
    # jump isn't just "one zoom step" like the per-frame
    # sweep below worries about -- it can be several levels
    # in one go. Too short a wait here left the destination-
    # photo sequence right after this (which reuses this
    # same still-settling frame as its own backdrop) reading
    # as noticeably more zoomed-in than the establishing
    # shot it's supposed to match once tiles finish loading.
    await page.wait_for_timeout(1500)
    warm_png = await page.screenshot(**_FRAME_SHOT)
    # The brief establishing hold only when the leg opens on
    # the map. A leg that opens on its departure photo goes
    # straight to that fullscreen photo: the hold showed as a
    # blink of bare map between the previous clip (the
    # attraction photo) and the photo shrinking into place.
    # The voice delay below is counted from the frames
    # actually written, so it stays in sync either way.
    # The leg opens on its DEPARTURE photo (fullscreen, shrinking
    # onto the start pin); the destination photo only when the
    # departure has none.
    # opening_photo False (a leg to or from a return stop): no fullscreen photo, the map opens it.
    # The previous leg ended with its photo card still up (hold_end_card): it rides along the slide.
    carried = (opening_view or {}).get("card")
    if not (carried and os.path.exists(str(carried.get("image") or ""))):
        carried = None
    if carried:
        await _show_carried(page, html_dir, port, carried)
        warm_png = await page.screenshot(**_FRAME_SHOT)

    opening_marker_px = _opening_marker_px(
        (smooth_df.iloc[0]["lon"], smooth_df.iloc[0]["lat"]), opening_view, output_size,
    )
    await _departure_photo(
        opening_marker_px, _write_frame, from_view, clip, fps, opening_view, opening_photo, start_popup_image,
        start_popup_freeze_seconds, dest_popup_image, dest_popup_freeze_seconds, warm_png,
    )

    await _pull_in(
        hud_minutes, page, _write_frame, locked_lon, locked_lat, locked_zoom, follow_pitch, intro_frames, c_glow,
        c_trail, _set_hud_card, _needle_js, rem_m0, rem_min0, banner_text0, dist_text0, walker_json0, from_view,
        _departure_name_opacity, carried, partial(_move_carried, page, carried, from_view, output_size),
    )
    if carried:
        await _fade_carried(page, fps, _write_frame)
