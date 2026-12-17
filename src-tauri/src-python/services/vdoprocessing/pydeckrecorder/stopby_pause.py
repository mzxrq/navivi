"""A stop-by's photo moment during a walking leg: the small leader-line card, its growth to fullscreen and
the cut into the leg's next piece (or a passing pip card)."""

from __future__ import annotations

import itertools
import os
import shutil
from typing import List, Optional, Tuple

from services import tuning

from .popupsequence import _wait_for_paint
from .leg_camera import _clear_card_spot, _ease_in_out_cubic, _project_lonlat_to_px

_card_numbers = itertools.count()  # every card's photo gets its own file name (see _play_stopby_photo_pause)

# Screenshot options for every frame a residential leg pipes into ffmpeg
# (read as mjpeg - see _record_leg's _spawn_ffmpeg). All frames of one pipe
# must share this format.
_FRAME_SHOT = {"type": "jpeg", "quality": tuning.LEG_FRAME_JPEG_QUALITY}


async def screen_props(page, extra: str = "") -> list:
    """[(left, top, w, h)] of the props on screen now (banners, stop chain, compass, summary/elevation card, caption,
    plus the `extra` selectors): a photo card is placed off them (leg_camera._clear_card_spot)."""
    selector = '[id^="hud-"], #section-caption' + (", " + extra if extra else "")
    return await page.evaluate(
        """(selector) => [...document.querySelectorAll(selector)]
            .filter((el) => getComputedStyle(el).display !== 'none' && Number(getComputedStyle(el).opacity) > 0)
            .map((el) => el.getBoundingClientRect())
            .filter((r) => r.width > 0 && r.height > 0)
            .map((r) => [r.left, r.top, r.width, r.height])""",
        selector,
    )


async def _back_from_the_clip(
    port, stopby, page, write_frame, cut_to_new_clip, fps, html_dir, trigger_index, has_attraction, marker_x,
    marker_y, full_box, anchor_x, anchor_y, card_box,
):
    """The new piece: opens on the photo (or the clip's last frame), shrinks into the card, holds and fades."""
    async def reopen_and_shrink(full_hold_sec: float) -> None:
        """The new piece opens on the photo fullscreen and shrinks into its card
        above the marker (as a leg opens on its photo), holds, then fades out."""
        await page.evaluate(
            """([ax, ay, mx, my]) => {
                const img = document.getElementById('stopby-preview');
                if (img) { img.style.filter = ''; img.style.opacity = '1'; }
                const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
                svg.id = 'stopby-leader';
                Object.assign(svg.style, {
                    position: 'fixed', inset: '0', width: '100vw', height: '100vh',
                    zIndex: '9997', pointerEvents: 'none',
                });
                const line = document.createElementNS(svg.namespaceURI, 'line');
                line.id = 'stopby-leader-line';
                line.setAttribute('x1', ax); line.setAttribute('y1', ay);
                line.setAttribute('x2', mx); line.setAttribute('y2', my);
                line.setAttribute('stroke', 'white'); line.setAttribute('stroke-width', '3');
                line.setAttribute('opacity', '0');
                svg.appendChild(line);
                document.body.appendChild(svg);
            }""",
            [anchor_x, anchor_y, marker_x, marker_y],
        )
        full_png = await page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(full_hold_sec * fps))):
            await write_frame(full_png)
        shrink_frames = max(1, int(tuning.FULLSCREEN_SHRINK_SECONDS * fps))
        for i in range(shrink_frames):
            t = _ease_in_out_cubic((i + 1) / shrink_frames)
            box = [f + (c - f) * t for f, c in zip(full_box, card_box)]
            await page.evaluate(
                """([left, top, w, h, radius, lineAlpha]) => {
                    const img = document.getElementById('stopby-preview');
                    if (img) {
                        img.style.left = left + 'px'; img.style.top = top + 'px';
                        img.style.width = w + 'px'; img.style.height = h + 'px';
                        img.style.borderRadius = radius + 'px';
                    }
                    const line = document.getElementById('stopby-leader-line');
                    if (line) line.setAttribute('opacity', lineAlpha);
                }""",
                [*box, 15.0 * t, max(0.0, t * 2.0 - 1.0)],
            )
            await write_frame(await page.screenshot(**_FRAME_SHOT))
        card_png = await page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(tuning.STOPBY_CARD_HOLD_SECONDS * fps))):
            await write_frame(card_png)
        fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
        for i in range(fade_frames):
            a = 1.0 - (i + 1) / fade_frames
            await page.evaluate(
                """([a]) => {
                    const img = document.getElementById('stopby-preview');
                    if (img) img.style.opacity = a;
                    const line = document.getElementById('stopby-leader-line');
                    if (line) line.setAttribute('opacity', a);
                }""",
                [a],
            )
            await write_frame(await page.screenshot(**_FRAME_SHOT))
        await page.evaluate(
            """() => {
                const svg = document.getElementById('stopby-leader'); if (svg) svg.remove();
                const img = document.getElementById('stopby-preview'); if (img) img.remove();
            }"""
        )

    # The canvas never stopped rendering across the cut: the walk's map/trail
    # are underneath the photo the whole time. Without a video the photo was already held fullscreen for freeze_sec
    # above, so the new piece only re-establishes it briefly; holding freeze_sec again showed the same still for
    # twice as long and pushed this piece's narration that much later.
    await cut_to_new_clip()
    after_video = stopby.get("popup_image_after") if has_attraction else None
    if after_video:
        # Back from the attraction video: the new piece opens on the video's last frame.
        after_name = f"stopby_after_{trigger_index}_{next(_card_numbers)}{os.path.splitext(after_video)[1]}"
        shutil.copy2(after_video, os.path.join(html_dir, after_name))
        await page.evaluate(
            """(url) => new Promise((resolve) => {
                const img = document.getElementById('stopby-preview');
                if (!img) return resolve();
                img.src = url;
                if (img.decode) { img.decode().then(resolve).catch(resolve); }
                else { img.onload = resolve; img.onerror = resolve; }
                setTimeout(resolve, 2000);
            })""",
            f"http://127.0.0.1:{port}/{after_name}",
        )
        await _wait_for_paint(page)
    await reopen_and_shrink(tuning.STOPBY_REOPEN_HOLD_SECONDS)


async def _passing_card(
    stopby, page, write_frame, cut_to_new_clip, fps, advance_frame, frame_index, frame_total, hold_seconds,
):
    """A landmark walked past: the card pops in and out while the walker keeps moving."""
    # Unconnected landmark: no growth, no attraction video, no leg
    # cut, and (unlike the shared pop-in/hold below) no freeze either
    # -- each rendered step also advances the walker one frame via
    # the caller's own `advance_frame`, so the dot/trail keep moving
    # under the card for the whole pop-in/hold/fade-out beat instead
    # of stalling. Falls back to a plain repeated screenshot (the old
    # frozen behavior) if the caller didn't wire up `advance_frame`.
    idx = frame_index
    pop_frames = max(1, int(0.3 * fps))
    fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
    hold_frames = max(1, int((hold_seconds or 1.2) * fps) - pop_frames - fade_frames)
    for i in range(pop_frames + hold_frames + fade_frames):
        if advance_frame is not None and idx >= frame_total:
            break  # walked up to the next trigger: give way to it rather than freeze the walker
        if i < pop_frames:
            alpha = _ease_in_out_cubic((i + 1) / pop_frames)
        elif i < pop_frames + hold_frames:
            alpha = 1.0
        else:
            fade_i = i - (pop_frames + hold_frames)
            alpha = 1.0 - ((fade_i + 1) / fade_frames)
        await page.evaluate(
            """([a]) => {
                const img = document.getElementById('stopby-preview');
                if (img) img.style.opacity = a;
                const cap = document.getElementById('stopby-caption');
                if (cap) cap.style.opacity = a;
                const line = document.getElementById('stopby-leader-line');
                if (line) line.setAttribute('opacity', a);
            }""",
            [alpha],
        )
        if advance_frame is not None and idx < frame_total:
            png_bytes = await advance_frame(idx)
            idx += 1
            if png_bytes is None:
                break
        else:
            await write_frame(await page.screenshot(**_FRAME_SHOT))
    await page.evaluate(
        """() => {
            const svg = document.getElementById('stopby-leader'); if (svg) svg.remove();
            const img = document.getElementById('stopby-preview'); if (img) img.remove();
            const cap = document.getElementById('stopby-caption'); if (cap) cap.remove();
        }"""
    )
    # Only a stop-by the leg planned a piece for ends a clip here; it is the one that carries `walk_seconds`
    # (leg_sequence's marker_plans). A street photo is "passing", and a stop-by the plan skipped (not visited
    # and not closed, see leg_sequence's stop_positions) must not cut either: the piece after it would inherit
    # the destination's whole narration with only the leftover walk, and leg_pieces froze the last frame to
    # cover the rest - 7 s of a held photo on tomogashimashuhen's 第四砲台跡.
    if not stopby.get("passing") and stopby.get("walk_seconds") is not None:
        await cut_to_new_clip()
    return idx


async def _put_card(stopby, page, view_lon, view_lat, zoom, output_size, pitch, pip_only, avoid_lonlat, img_url):
    """Places the card off the route and the panels and puts it (hidden) on the page."""
    freeze_sec = float(stopby.get("freeze_seconds") or tuning.POPUP_MIN_DISPLAY_SECONDS)
    freeze_sec = min(max(freeze_sec, tuning.POPUP_MIN_DISPLAY_SECONDS), tuning.POPUP_FREEZE_SECONDS_MAX)

    out_w, out_h = output_size
    marker_x, marker_y = _project_lonlat_to_px(
        stopby["lon"], stopby["lat"], view_lon, view_lat, zoom, output_size, pitch=pitch
    )
    full_box = (0.0, 0.0, float(out_w), float(out_h))
    # Small leader card, same aspect ratio as the frame itself (keeps the
    # object-fit:cover crop identical at every size -- see the leg-opening
    # sequence's own note on why this matters), floated just above the
    # marker with a leader line connecting its bottom edge down to it. Same
    # size for every card regardless of pip_only -- a pip stays this size
    # the whole time, a connected stop-by's card only starts here before
    # growing to fullscreen, but there's no reason for the two to look
    # like different card sizes in the moment before that growth.
    card_w = tuning.STREET_PHOTO_CARD_WIDTH if stopby.get("street_view") else float(stopby.get("card_width") or 200.0)
    card_h = card_w * (float(out_h) / float(out_w))
    # 64, not 26: the stop-by's own name pill can land above, below or beside its marker (whichever clears
    # the route), with only ~12px of its own clearance -- 26 wasn't enough room, so the card (a DOM image,
    # always painted over the canvas pill underneath it) ended up sitting right on top of the pill.
    card_gap = 64.0
    card_margin = 16.0
    # Clamped to stay fully inside the frame -- a marker near an edge (see
    # the screenshot that prompted this: 石標 sitting right near the top
    # edge) used to float this card straight off-screen, floating it
    # centered/above the marker unconditionally with no bounds check at
    # all. The leader line's own anchor point is recomputed from the
    # CLAMPED box below (its bottom-center), not the marker's raw
    # position, so it still visibly connects to wherever the card actually
    # ended up instead of pointing at empty space.
    card_left = min(
        max(marker_x - card_w / 2.0, card_margin), out_w - card_w - card_margin
    )
    card_top = min(
        max(marker_y - card_gap - card_h, card_margin), out_h - card_h - card_margin
    )
    anchor_x, anchor_y = card_left + card_w / 2.0, card_top + card_h
    # Props already on screen (summary/elevation card, banner, compass, another photo card): the card keeps off them.
    obstacles = await screen_props(page, "#my-popup-pip, #leg-dest-preview")
    route_px = [
        _project_lonlat_to_px(lo, la, view_lon, view_lat, zoom, output_size, pitch=pitch) for lo, la in avoid_lonlat or ()
    ]
    if route_px or obstacles:
        card_left, card_top = _clear_card_spot(
            route_px, marker_x, marker_y, card_w, card_h, card_gap, card_margin, out_w, out_h, obstacles,
        )
        anchor_x = min(max(marker_x, card_left), card_left + card_w)
        anchor_y = min(max(marker_y, card_top), card_top + card_h)
    card_box = (card_left, card_top, card_w, card_h)

    await page.evaluate(
        """([url, left, top, w, h, ax, ay, mx, my, title]) => new Promise((resolve) => {
            if (title) {
                // The place's name on a dark strip along the photo's bottom, as on the overview's cards.
                const cap = document.createElement('div');
                cap.id = 'stopby-caption';
                cap.textContent = title;
                const ch = Math.round(h * 0.2);
                Object.assign(cap.style, {
                    position: 'fixed', zIndex: '9999', left: left + 'px', top: (top + h - ch) + 'px',
                    width: w + 'px', height: ch + 'px', lineHeight: ch + 'px', opacity: '0',
                    background: 'rgba(24,26,32,0.86)', color: 'white', textAlign: 'center',
                    fontWeight: '700', fontSize: Math.round(ch * 0.5) + 'px',
                    fontFamily: '"Noto Sans JP", sans-serif', borderRadius: '0 0 15px 15px',
                    whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', padding: '0 12px',
                    boxSizing: 'border-box',
                });
                document.body.appendChild(cap);
            }
            const img = document.createElement('img');
            img.id = 'stopby-preview';
            img.src = url;
            Object.assign(img.style, {
                position: 'fixed', zIndex: '9998',
                left: left + 'px', top: top + 'px', width: w + 'px', height: h + 'px',
                objectFit: 'cover', opacity: '0', borderRadius: '15px',
                boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
            });
            document.body.appendChild(img);

            const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            svg.id = 'stopby-leader';
            Object.assign(svg.style, {
                position: 'fixed', inset: '0', width: '100vw', height: '100vh',
                zIndex: '9997', pointerEvents: 'none',
            });
            const line = document.createElementNS(svg.namespaceURI, 'line');
            line.id = 'stopby-leader-line';
            line.setAttribute('x1', ax); line.setAttribute('y1', ay);
            line.setAttribute('x2', mx); line.setAttribute('y2', my);
            line.setAttribute('stroke', 'white'); line.setAttribute('stroke-width', '3');
            line.setAttribute('opacity', '0');
            // No dot of its own: the landmark layer already marks the stop-by.
            svg.appendChild(line);
            document.body.appendChild(svg);

            if (img.decode) { img.decode().then(resolve).catch(resolve); }
            else { img.onload = resolve; img.onerror = resolve; }
            setTimeout(resolve, 2000);
        })""",
        [img_url, card_box[0], card_box[1], card_box[2], card_box[3], anchor_x, anchor_y, marker_x, marker_y,
         str(stopby.get("label") or "") if pip_only and stopby.get("street_view") else ""],
    )
    await _wait_for_paint(page)
    return anchor_x, anchor_y, card_box, freeze_sec, full_box, marker_x, marker_y


async def _play_stopby_photo_pause(
    page, write_frame, cut_to_new_clip, fps, html_dir, port, stopby,
    view_lon, view_lat, zoom, output_size, trigger_index, pitch,
    pip_only: bool = False,
    advance_frame=None, frame_index: int = 0, frame_total: int = 0,
    small_hold_seconds: Optional[float] = None,
    avoid_lonlat: Optional[List[Tuple[float, float]]] = None,
    hold_seconds: Optional[float] = None,
):
    """`avoid_lonlat`: the leg's route; the card goes where it covers the least of it.
    `hold_seconds` (pip_only): the card's whole time on screen, from a street view's {view}…{/view}; else ~1.2 s.

    Pauses the walk right where it is, for a connected stop-by (see
    `landmarks` docstring): its own photo pops in as a small leader-line
    card anchored on the marker's own on-screen position (computed from
    the LOCKED camera's known, unmoving viewState -- see
    `_project_lonlat_to_px`), holds, then the ending depends on whether
    this waypoint already has a GENERATED attraction video (the separate
    img2vdo.py/attraction_step.py pipeline stage -- `stopby["attraction_video"]`,
    set by route2vdo.py):

    - No attraction video: the card GROWS to fullscreen, then CUTS the
      leg into a new file (`cut_to_new_clip` closes the current one and
      opens a fresh one, mid-function -- the underlying page/deck.gl
      canvas never stops running, only the ffmpeg sink changes); that new
      file opens on the same fullscreen photo, holds, and shrinks back
      down to nothing right on the marker before the walk resumes.
    - Has an attraction video (`image_display` is ignored - always
      fullscreen): `popup_image` is that video's first frame, so the clip
      cuts the moment it is fullscreen; the new file opens on
      `popup_image_after` (the video's last frame) and shrinks it the same way.

    `pip_only`: for an UNCONNECTED landmark with its own photo -- the
    route only passes NEAR it, so unlike a connected stop-by the walk
    never actually stops there, has no attraction video, and never cuts
    the leg into an extra file. The walker keeps moving along the route
    for the whole pop-in/hold/fade-out beat (via `advance_frame`, the
    caller's own per-frame walker-draw callback) instead of freezing --
    a "look, passing this" aside, not an arrival. Returns the next
    unconsumed frame index so the caller's own loop can resume exactly
    where this left off."""
    photo_path = stopby.get("popup_image")
    if not photo_path or not os.path.exists(photo_path):
        return frame_index  # the pip caller resumes its walk from here

    has_attraction = bool(stopby.get("attraction_video"))

    # A per-call UNIQUE filename (not a fixed "stopby_preview.jpg" reused
    # every time this runs) -- a leg with more than one connected stop-by
    # otherwise has every one of them request the exact SAME URL, and the
    # browser's own HTTP cache happily serves back whichever photo it
    # fetched FIRST for every subsequent stop-by, regardless of the file on
    # disk having been overwritten with the next one's actual photo -- the
    # "duplicate image" this trigger index makes impossible. Two cards can share a frame index (a {view wait} card
    # ending where the next {view} starts showed the first photo under the second name), so each copy is unique.
    img_ext = os.path.splitext(photo_path)[1] or ".jpg"
    img_name = f"stopby_preview_{trigger_index}_{next(_card_numbers)}{img_ext}"
    shutil.copy2(photo_path, os.path.join(html_dir, img_name))
    img_url = f"http://127.0.0.1:{port}/{img_name}"

    anchor_x, anchor_y, card_box, freeze_sec, full_box, marker_x, marker_y = await _put_card(
        stopby, page, view_lon, view_lat, zoom, output_size, pitch, pip_only, avoid_lonlat, img_url,
    )

    if pip_only:
        return await _passing_card(
            stopby, page, write_frame, cut_to_new_clip, fps, advance_frame, frame_index, frame_total,
            hold_seconds,
        )

    # Pop-in: card + leader line fade/ease in together at their fixed,
    # already-final position (no motion yet -- see the growth phase below
    # for that) -- mirrors the leg-opening sequence's own pop-in beat.
    pop_frames = max(1, int(0.3 * fps))
    for i in range(pop_frames):
        alpha = _ease_in_out_cubic((i + 1) / pop_frames)
        await page.evaluate(
            """([a]) => {
                const img = document.getElementById('stopby-preview');
                if (img) img.style.opacity = a;
                const line = document.getElementById('stopby-leader-line');
                if (line) line.setAttribute('opacity', a);
            }""",
            [alpha],
        )
        await write_frame(await page.screenshot(**_FRAME_SHOT))

    # The small card stays up for `small_hold_seconds` when the walker got here
    # early and is waiting for the narration to finish; only then does it grow.
    hold_png = await page.screenshot(**_FRAME_SHOT)
    for _ in range(max(1, int((0.5 if small_hold_seconds is None else small_hold_seconds) * fps))):
        await write_frame(hold_png)

    # Grow: card -> fullscreen, leader line fading out as it goes (there's
    # nothing left to "point at" once the photo covers the whole frame).
    # This is the LAST beat of the CURRENT clip -- cut_to_new_clip below
    # closes it the instant this loop ends.
    grow_frames = max(1, int(tuning.FULLSCREEN_GROW_SECONDS * fps))
    for i in range(grow_frames):
        t = _ease_in_out_cubic((i + 1) / grow_frames)
        left = card_box[0] + (full_box[0] - card_box[0]) * t
        top = card_box[1] + (full_box[1] - card_box[1]) * t
        w = card_box[2] + (full_box[2] - card_box[2]) * t
        h = card_box[3] + (full_box[3] - card_box[3]) * t
        radius = 15.0 * (1.0 - t)
        await page.evaluate(
            """([left, top, w, h, radius, lineAlpha]) => {
                const img = document.getElementById('stopby-preview');
                if (img) {
                    img.style.left = left + 'px'; img.style.top = top + 'px';
                    img.style.width = w + 'px'; img.style.height = h + 'px';
                    img.style.borderRadius = radius + 'px';
                }
                const line = document.getElementById('stopby-leader-line');
                if (line) line.setAttribute('opacity', lineAlpha);
            }""",
            [left, top, w, h, radius, max(0.0, 1.0 - t * 2.0)],
        )
        await write_frame(await page.screenshot(**_FRAME_SHOT))

    # The leader line/dot have no further use once fullscreen -- gone
    # before the cut so the NEW clip never inherits a stray leftover node.
    await page.evaluate(
        "() => { const svg = document.getElementById('stopby-leader'); if (svg) svg.remove(); }"
    )

    # Hold at fullscreen size BEFORE cutting -- the grow animation used to run
    # straight into the cut, leaving the photo at full size for a single frame
    # before vanishing; a viewer never actually got to register it fullscreen.
    grown_png = await page.screenshot(**_FRAME_SHOT)
    # Before an attraction video the picture is not held: it is that video's first frame, so the video just starts.
    for _ in range(1 if has_attraction else max(1, int(freeze_sec * fps))):
        await write_frame(grown_png)

    await _back_from_the_clip(
        port, stopby, page, write_frame, cut_to_new_clip, fps, html_dir, trigger_index, has_attraction, marker_x,
        marker_y, full_box, anchor_x, anchor_y, card_box,
    )
