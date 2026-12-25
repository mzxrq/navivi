# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/stopby_pause.md

from __future__ import annotations

import itertools
import os
import shutil
from typing import List, Optional, Tuple

from services import tuning

from .popupsequence import _wait_for_paint
from .leg_camera import _clear_card_spot, _ease_in_out_cubic, _open_spot, _project_lonlat_to_px
from .leg_card_plan import CARD_WIDTH

_card_numbers = itertools.count()  # every card's photo gets its own file name (see _play_stopby_photo_pause)

_SUBTITLES_FROM = 0.83  # of the frame height: burned subtitles sit below this

_FRAME_SHOT = {"type": "jpeg", "quality": tuning.LEG_FRAME_JPEG_QUALITY}


async def screen_props(page, extra: str = "") -> list:
    selector = '[id^="hud-"], #section-caption' + (", " + extra if extra else "")
    return await page.evaluate(
        """(selector) => [...document.querySelectorAll(selector)]
            .filter((el) => getComputedStyle(el).display !== 'none' && Number(getComputedStyle(el).opacity) > 0)
            .map((el) => el.getBoundingClientRect())
            .filter((r) => r.width > 0 && r.height > 0)
            .map((r) => [r.left, r.top, r.width, r.height])""",
        selector,
    )


async def _map_boxes(page, view, output_size, pitch) -> list:
    """[(left, top, w, h)] of the place names and pins the map shows now."""
    icons = await page.evaluate(
        """() => ((window.deckgl && window.deckgl.props.layers) || [])
            .filter((l) => /label|pin/.test(l.id) && Array.isArray(l.props.data))
            .flatMap((l) => l.props.data.filter((d) => d.icon).map((d) => {
                const size = typeof l.props.getSize === 'number' ? l.props.getSize : 60;
                const w = d.icon.width * size / d.icon.height;
                const [dx, dy] = d.offset || [0, 0];
                return [d.lon, d.lat, dx - w / 2, d.icon.anchorY ? -size : dy - size / 2, w, size];
            }))"""
    )
    boxes = []
    for lon, lat, dx, dy, w, h in icons or []:
        x, y = _project_lonlat_to_px(lon, lat, *view, output_size, pitch=pitch)
        boxes.append((x + dx, y + dy, w, h))
    return boxes


async def _back_from_the_clip(
    port, stopby, page, write_frame, cut_to_new_clip, fps, html_dir, trigger_index, has_attraction, marker_x,
    marker_y, full_box, anchor_x, anchor_y, card_box,
):
    """The new piece: opens on the photo (or the clip's last frame), shrinks into the card, holds and fades."""
    async def reopen_and_shrink(full_hold_sec: float) -> None:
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
    slide=None,
):
    """A landmark walked past: the card pops in and out while the walker keeps moving. `slide`: (dx, dy) from the
    card's place to the pin it slides out of and back into."""
    idx = frame_index
    pop_frames = max(1, int((tuning.STOPBY_PHOTO_SLIDE_SECONDS if slide else 0.3) * fps))
    fade_frames = max(1, int((tuning.STOPBY_PHOTO_SLIDE_SECONDS if slide else tuning.LEG_PHOTO_FADE_SECONDS) * fps))
    whole = hold_seconds or (tuning.STOPBY_PHOTO_SECONDS if slide else 1.2)
    hold_frames = max(1, int(whole * fps) - pop_frames - fade_frames)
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
        move = ""
        if slide:
            out = _ease_in_out_cubic(alpha) if i >= pop_frames else alpha
            move = f"translate({slide[0] * (1 - out):.2f}px, {slide[1] * (1 - out):.2f}px) scale({0.12 + 0.88 * out:.4f})"
            alpha = min(1.0, out * 2.5)
        await page.evaluate(
            """([a, move]) => {
                const img = document.getElementById('stopby-preview');
                if (img) img.style.opacity = a;
                if (img && move) Object.assign(img.style, { willChange: 'transform', transform: move });
                const cap = document.getElementById('stopby-caption');
                if (cap) cap.style.opacity = a;
                const line = document.getElementById('stopby-leader-line');
                if (line && !move) line.setAttribute('opacity', a);
            }""",
            [alpha, move],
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
    if not stopby.get("passing") and stopby.get("walk_seconds") is not None:
        await cut_to_new_clip()
    return idx


async def _put_card(stopby, page, view_lon, view_lat, zoom, output_size, pitch, pip_only, avoid_lonlat, img_url,
                    hud_boxes=()):
    """Places the card off the route and the panels and puts it (hidden) on the page."""
    freeze_sec = float(stopby.get("freeze_seconds") or tuning.POPUP_MIN_DISPLAY_SECONDS)
    freeze_sec = min(max(freeze_sec, tuning.POPUP_MIN_DISPLAY_SECONDS), tuning.POPUP_FREEZE_SECONDS_MAX)

    out_w, out_h = output_size
    marker_x, marker_y = _project_lonlat_to_px(
        stopby["lon"], stopby["lat"], view_lon, view_lat, zoom, output_size, pitch=pitch
    )
    full_box = (0.0, 0.0, float(out_w), float(out_h))
    slides = pip_only and not stopby.get("street_view")
    card_w = tuning.STREET_PHOTO_CARD_WIDTH if stopby.get("street_view") else CARD_WIDTH if slides else 200.0
    card_h = card_w * (float(out_h) / float(out_w))
    card_gap = 64.0
    card_margin = 16.0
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
    if slides:
        names = await _map_boxes(page, (view_lon, view_lat, zoom), output_size, pitch)
        subtitles = (0.0, out_h * _SUBTITLES_FROM, float(out_w), out_h * (1 - _SUBTITLES_FROM))
        huds = [(x0, y0, x1 - x0, y1 - y0) for x0, y0, x1, y1 in hud_boxes]
        card_left, card_top = _open_spot(
            [*route_px, (marker_x, marker_y)], [*(obstacles or []), *names, *huds, subtitles], card_w, card_h, card_margin, out_w, out_h)
    elif route_px or obstacles:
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
    hud_boxes=(),
):
    photo_path = stopby.get("popup_image")
    if not photo_path or not os.path.exists(photo_path):
        return frame_index  # the pip caller resumes its walk from here

    has_attraction = bool(stopby.get("attraction_video"))

    img_ext = os.path.splitext(photo_path)[1] or ".jpg"
    img_name = f"stopby_preview_{trigger_index}_{next(_card_numbers)}{img_ext}"
    shutil.copy2(photo_path, os.path.join(html_dir, img_name))
    img_url = f"http://127.0.0.1:{port}/{img_name}"

    anchor_x, anchor_y, card_box, freeze_sec, full_box, marker_x, marker_y = await _put_card(
        stopby, page, view_lon, view_lat, zoom, output_size, pitch, pip_only, avoid_lonlat, img_url,
        hud_boxes,
    )

    if pip_only:
        return await _passing_card(
            stopby, page, write_frame, cut_to_new_clip, fps, advance_frame, frame_index, frame_total,
            hold_seconds,
            slide=None if stopby.get("street_view") else (
                marker_x - card_box[0] - card_box[2] / 2, marker_y - card_box[1] - card_box[3] / 2),
        )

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

    hold_png = await page.screenshot(**_FRAME_SHOT)
    for _ in range(max(1, int((0.5 if small_hold_seconds is None else small_hold_seconds) * fps))):
        await write_frame(hold_png)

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

    await page.evaluate(
        "() => { const svg = document.getElementById('stopby-leader'); if (svg) svg.remove(); }"
    )

    grown_png = await page.screenshot(**_FRAME_SHOT)
    # Before an attraction video the picture is not held: it is that video's first frame, so the video just starts.
    for _ in range(1 if has_attraction else max(1, int(freeze_sec * fps))):
        await write_frame(grown_png)

    await _back_from_the_clip(
        port, stopby, page, write_frame, cut_to_new_clip, fps, html_dir, trigger_index, has_attraction, marker_x,
        marker_y, full_box, anchor_x, anchor_y, card_box,
    )
