"""The photo cards a 3D leg plays: the opening previews and the arrival photo (frames written through `LegClip`)."""

import math
import os
import shutil
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Optional

from services import tuning

from .leg_camera import _clear_card_spot, _ease_in_out_cubic, _project_lonlat_to_px
from .popupsequence import _wait_for_paint
from .stopby_pause import _FRAME_SHOT, screen_props


@dataclass
class LegClip:
    """The page and the clip a leg is being recorded into."""

    page: Any
    port: int
    html_dir: str
    output_size: tuple
    fps: int
    write_frame: Callable[[bytes], Awaitable[None]]
    smooth_df: Any  # the leg's route, so a card goes where it covers the least of it
    end_card: Dict[str, Any]  # filled with the card left up at the end
    hold_end_card: bool


async def play_leg_photo_card(
    clip: LegClip, image_path, freeze_seconds_raw, card_key: str, marker_px=None, grow: bool = False,
    cut_after: bool = False, hold_seconds: Optional[float] = None,
    quick: bool = False, small_hold_seconds: Optional[float] = None,
    pip_end: bool = False, view=None, prefer_top: bool = False,
) -> bool:
    """Shared by every one of this leg's photo beats -- the opening
    departure preview (`start_popup_image`, only ever set on the trip's
    very first leg), the opening destination preview
    (`dest_popup_image`), and the at-arrival destination preview (see
    this function's own arrival caller) -- called one after another
    (never concurrently) on this leg's single page/DOM, so all three
    safely reuse the same element ids; `card_key` only needs to keep
    their COPIED IMAGE FILEs distinct (see pedestrian.py's own stop-by
    trigger_index comment on why a shared filename risks serving the
    wrong cached photo).

    `marker_px`: where the card's leader line points -- defaults to the
    viewport's own center (correct for the two OPENING previews, whose
    camera is centered exactly on the start marker for that whole warm
    phase -- see the warm_js call). The at-arrival call passes the
    destination pin's own actual on-screen position instead (projected
    via `_project_lonlat_to_px`), since the locked camera does NOT
    recenter on it.

    `grow` (default False): fullscreen photo -> shrink to a small
    leader-line card -> freeze -> fade out -- used for the two OPENING
    previews. True reverses the direction -- pops in AT the small card
    size (leader line already drawn) -> holds -> GROWS to fullscreen ->
    freeze -> fade out -- mirroring `_play_stopby_photo_pause`'s own
    card-then-fullscreen treatment, so the at-arrival preview reads
    consistently with every other in-route popup instead of standing
    out as the only fullscreen-first one.

    `cut_after` (grow only): skips the fade-out -- holds at fullscreen
    for `freeze_sec` then returns immediately, leaving the fullscreen
    photo as the last frame written. The caller is expected to end the
    clip right there (no outro afterward) rather than write anything
    more after this returns.

    `hold_seconds`: overrides how long the photo is held at its final
    size, replacing both the waypoint's own `freeze_seconds_raw` AND the
    POPUP_MIN_DISPLAY_SECONDS floor it would otherwise be clamped to --
    the at-arrival caller uses it for a hold deliberately shorter than
    that floor.

    Returns True if it actually played something (a caller that also
    wants to skip its own post-photo steps, like the outro, checks
    this instead of re-deriving "did this leg have a photo" itself)."""
    if not image_path or not os.path.exists(image_path):
        return False
    img_ext = os.path.splitext(image_path)[1] or ".jpg"
    img_name = f"leg_photo_card_{card_key}{img_ext}"
    shutil.copy2(image_path, os.path.join(clip.html_dir, img_name))
    img_url = f"http://127.0.0.1:{clip.port}/{img_name}"

    # quick (the at-arrival photo): a brief pop-in and an immediate grow
    # to fullscreen - a transition, not a beat to sit on.
    fade_in_s, small_hold_s, grow_s = (0.2, 0.0, tuning.FULLSCREEN_GROW_SECONDS) if quick else (0.3, 0.4, tuning.FULLSCREEN_GROW_SECONDS)
    if small_hold_seconds is not None:
        small_hold_s = float(small_hold_seconds)  # arrived early: the small card waits for the voice
    if hold_seconds is not None:
        # Explicit override -- NOT run through the POPUP_MIN_DISPLAY_
        # SECONDS floor below, since the only caller that passes it
        # deliberately wants a hold shorter than that floor (see
        # tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS).
        freeze_sec = float(hold_seconds)
    else:
        freeze_sec = (
            float(freeze_seconds_raw)
            if freeze_seconds_raw is not None
            else tuning.POPUP_MIN_DISPLAY_SECONDS
        )
        freeze_sec = min(
            max(freeze_sec, tuning.POPUP_MIN_DISPLAY_SECONDS),
            tuning.POPUP_FREEZE_SECONDS_MAX,
        )

    out_w, out_h = clip.output_size

    card_w = 360.0
    # Same aspect ratio as the fullscreen frame itself (not the photo's
    # own natural aspect ratio) -- with object-fit:cover, changing the
    # BOX's aspect ratio mid-shrink/grow changes which slice of the
    # photo is visible, so the image read as swapping to a different
    # crop/zoom partway through. Keeping the box's aspect ratio
    # constant throughout means the same crop is shown at every size,
    # just scaled.
    card_h = card_w * (float(out_h) / float(out_w))
    full_box = (0.0, 0.0, float(out_w), float(out_h))
    if marker_px is None:
        # The camera is centered exactly on the start marker for this
        # whole phase (see warm_js in the caller), so its on-screen
        # position is simply the viewport's own center -- no need to
        # reproject lon/lat to pixels.
        marker_px = (out_w / 2.0, out_h / 2.0)

    # Place the popup image floating directly above the marker, instead
    # of shoving it into a random corner. Target the top of the
    # teardrop pin (which is 44px tall).
    leader_target_y = marker_px[1] - 44.0
    # 108px, not 64: the pin's own name label floats ABOVE the pin (pin_icons.label_offset's own
    # clear_above=64 band) with its own ~34px height on top of that -- 64 only cleared the pin
    # itself, so the card's bottom edge still landed right on the label sitting over it.
    card_gap = 108.0
    card_left = marker_px[0] - card_w / 2.0
    card_top = leader_target_y - card_gap - card_h
    # Clamped to stay fully on screen -- the shrink path's marker_px is
    # always the viewport center so this never kicks in there, but the
    # at-arrival grow path's marker_px is the destination pin's REAL
    # position, which can sit close enough to an edge that the
    # marker-relative placement above would push the card partway off
    # frame. The leader line still points at marker_px itself
    # (unclamped) -- only the card's own box is kept in bounds.
    edge_margin = 20.0
    card_left = min(max(card_left, edge_margin), out_w - card_w - edge_margin)
    card_top = min(max(card_top, edge_margin), out_h - card_h - edge_margin)
    anchor_x = card_left + card_w / 2.0
    anchor_y = card_top + card_h
    if view is not None:
        # `view` (lon, lat, zoom, pitch): the camera this card is shown in; the card goes where it covers
        # the least of the route line (it used to sit straight above the pin, on top of the line).
        route_px = [
            _project_lonlat_to_px(lo, la, view[0], view[1], view[2], clip.output_size, pitch=view[3])
            for lo, la in zip(clip.smooth_df["lon"], clip.smooth_df["lat"])
        ]
        card_left, card_top = _clear_card_spot(
            route_px, marker_px[0], leader_target_y, card_w, card_h, card_gap, edge_margin, out_w, out_h,
            await screen_props(clip.page),  # off the banners, stop chain, compass and summary card too
            prefer_top=prefer_top,
        )
        anchor_x = min(max(marker_px[0], card_left), card_left + card_w)
        anchor_y = min(max(leader_target_y, card_top), card_top + card_h)
    card_box = (card_left, card_top, card_w, card_h)

    # Leader line: a short stub toward the marker rather than a full connector reaching it. The pin
    # and its own name label are deck.gl layers painted on the canvas BELOW this HTML/SVG overlay, so
    # a line drawn all the way to the marker visibly crossed over both of them. Stopping well short
    # reads as the line simply continuing on behind them instead.
    _leader_dx = marker_px[0] - anchor_x
    _leader_dy = leader_target_y - anchor_y
    _leader_dist = math.hypot(_leader_dx, _leader_dy)
    _leader_stub = min(_leader_dist, 40.0)
    if _leader_dist > 1e-6:
        leader_end_x = anchor_x + _leader_dx * (_leader_stub / _leader_dist)
        leader_end_y = anchor_y + _leader_dy * (_leader_stub / _leader_dist)
    else:
        leader_end_x, leader_end_y = anchor_x, anchor_y

    if grow:
        # Pop in AT the small card size with the leader line already
        # drawn (mirrors _play_stopby_photo_pause's own card-then-
        # fullscreen treatment) -- then grows to fullscreen below,
        # instead of opening fullscreen and shrinking down.
        await clip.page.evaluate(
            """([url, left, top, w, h, x1, y1, x2, y2]) => new Promise((resolve) => {
                const img = document.createElement('img');
                img.id = 'leg-dest-preview';
                img.src = url;
                Object.assign(img.style, {
                    position: 'fixed', zIndex: '9998',
                    left: left + 'px', top: top + 'px', width: w + 'px', height: h + 'px',
                    objectFit: 'cover', opacity: '0', borderRadius: '15px',
                    boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
                });
                document.body.appendChild(img);

                const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
                svg.id = 'leg-dest-leader';
                Object.assign(svg.style, {
                    position: 'fixed', inset: '0', width: '100vw', height: '100vh',
                    zIndex: '9997', pointerEvents: 'none',
                });
                const line = document.createElementNS(svg.namespaceURI, 'line');
                line.id = 'leg-dest-leader-line';
                line.setAttribute('x1', x1); line.setAttribute('y1', y1);
                line.setAttribute('x2', x2); line.setAttribute('y2', y2);
                line.setAttribute('stroke', 'white');
                line.setAttribute('stroke-width', '3');
                line.setAttribute('opacity', '0');
                svg.appendChild(line);
                document.body.appendChild(svg);

                if (img.decode) { img.decode().then(resolve).catch(resolve); }
                else { img.onload = resolve; img.onerror = resolve; }
                setTimeout(resolve, 2000);
            })""",
            [
                img_url, card_box[0], card_box[1], card_box[2], card_box[3],
                anchor_x, anchor_y, leader_end_x, leader_end_y,
            ],
        )
        await _wait_for_paint(clip.page)

        fade_in_frames = max(1, int(fade_in_s * clip.fps))
        for i in range(fade_in_frames):
            alpha = (i + 1) / fade_in_frames
            await clip.page.evaluate(
                """(alpha) => {
                    const img = document.getElementById('leg-dest-preview');
                    if (img) img.style.opacity = alpha;
                    const line = document.getElementById('leg-dest-leader-line');
                    if (line) line.setAttribute('opacity', alpha);
                }""",
                alpha,
            )
            await clip.write_frame(await clip.page.screenshot(**_FRAME_SHOT))

        hold_small_png = await clip.page.screenshot(**_FRAME_SHOT)
        if pip_end:
            # image_display "pip": the photo stays a small card - it never
            # grows. It holds (at least a beat, longer if the walker is
            # waiting for the voice), then fades: the clip ends on the plain
            # map, the frame the next leg opens on (`opening_view`).
            for _ in range(max(1, int(max(0.5, small_hold_s) * clip.fps))):
                await clip.write_frame(hold_small_png)
            if clip.hold_end_card:
                clip.end_card.update(image=image_path, box=list(card_box), anchor=[anchor_x, anchor_y],
                                marker=[leader_end_x, leader_end_y])
                return True
            fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * clip.fps))
            for i in range(fade_frames):
                await clip.page.evaluate(
                    """(alpha) => {
                        const img = document.getElementById('leg-dest-preview');
                        if (img) img.style.opacity = alpha;
                        const line = document.getElementById('leg-dest-leader-line');
                        if (line) line.setAttribute('opacity', alpha);
                    }""",
                    1.0 - (i + 1) / fade_frames,
                )
                await clip.write_frame(await clip.page.screenshot(**_FRAME_SHOT))
            return True
        for _ in range(int(small_hold_s * clip.fps) if quick else max(1, int(small_hold_s * clip.fps))):
            await clip.write_frame(hold_small_png)

        grow_frames = max(1, int(grow_s * clip.fps))
        for i in range(grow_frames):
            t = _ease_in_out_cubic((i + 1) / grow_frames)
            left = card_box[0] + (full_box[0] - card_box[0]) * t
            top = card_box[1] + (full_box[1] - card_box[1]) * t
            w = card_box[2] + (full_box[2] - card_box[2]) * t
            h = card_box[3] + (full_box[3] - card_box[3]) * t
            radius = 15.0 * (1.0 - t)
            # Leader line fades out over the first ~2/3 of the grow so
            # it's gone well before the card fills the frame (a line
            # still pointing at a full-bleed image reads as a stray
            # mark, not a callout).
            line_alpha = max(0.0, 1.0 - t * 1.5)
            await clip.page.evaluate(
                """([left, top, w, h, radius, alpha]) => {
                    const img = document.getElementById('leg-dest-preview');
                    if (img) {
                        img.style.left = left + 'px';
                        img.style.top = top + 'px';
                        img.style.width = w + 'px';
                        img.style.height = h + 'px';
                        img.style.borderRadius = radius + 'px';
                    }
                    const line = document.getElementById('leg-dest-leader-line');
                    if (line) line.setAttribute('opacity', alpha);
                }""",
                [left, top, w, h, radius, line_alpha],
            )
            await clip.write_frame(await clip.page.screenshot(**_FRAME_SHOT))

        full_hold_png = await clip.page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(freeze_sec * clip.fps))):
            await clip.write_frame(full_hold_png)

        if cut_after:
            # No fade-out, no cleanup evaluate -- the fullscreen photo
            # is meant to be the LAST frame this clip ever writes; the
            # caller ends the clip right after this returns instead of
            # continuing on to an outro.
            return True

        fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * clip.fps))
        for i in range(fade_frames):
            alpha = 1.0 - ((i + 1) / fade_frames)
            await clip.page.evaluate(
                """(alpha) => {
                    const img = document.getElementById('leg-dest-preview');
                    if (img) img.style.opacity = alpha;
                }""",
                alpha,
            )
            await clip.write_frame(await clip.page.screenshot(**_FRAME_SHOT))

        await clip.page.evaluate(
            """() => {
                const img = document.getElementById('leg-dest-preview');
                if (img) img.remove();
                const svg = document.getElementById('leg-dest-leader');
                if (svg) svg.remove();
            }"""
        )
        return True

    await clip.page.evaluate(
        """([url, w, h]) => new Promise((resolve) => {
            const img = document.createElement('img');
            img.id = 'leg-dest-preview';
            img.src = url;
            Object.assign(img.style, {
                position: 'fixed', zIndex: '9998',
                left: '0px', top: '0px', width: w + 'px', height: h + 'px',
                objectFit: 'cover', opacity: '1',
                boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
            });
            document.body.appendChild(img);
            if (img.decode) { img.decode().then(resolve).catch(resolve); }
            else { img.onload = resolve; img.onerror = resolve; }
            setTimeout(resolve, 2000);
        })""",
        [img_url, out_w, out_h],
    )
    await _wait_for_paint(clip.page)

    hold_full_png = await clip.page.screenshot(**_FRAME_SHOT)
    for _ in range(max(1, int(0.4 * clip.fps))):
        await clip.write_frame(hold_full_png)

    # Leader line: a thin callout from the card's near (bottom-left)
    # corner down to the start marker, with a small dot at the marker
    # end -- an SVG overlay rather than a deck.gl layer since it needs
    # to track the CARD's own screen-space animation, not a map
    # coordinate. Added once here, then just updated in place through
    # the shrink/freeze/fade phases below.
    await clip.page.evaluate(
        """([x2, y2]) => {
            const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            svg.id = 'leg-dest-leader';
            Object.assign(svg.style, {
                position: 'fixed', inset: '0', width: '100vw', height: '100vh',
                zIndex: '9997', pointerEvents: 'none',
            });
            const line = document.createElementNS(svg.namespaceURI, 'line');
            line.id = 'leg-dest-leader-line';
            line.setAttribute('stroke', 'white');
            line.setAttribute('stroke-width', '3');
            line.setAttribute('opacity', '0');
            svg.appendChild(line);
            document.body.appendChild(svg);
        }""",
        [marker_px[0], leader_target_y],
    )

    shrink_frames = max(1, int(tuning.FULLSCREEN_SHRINK_SECONDS * clip.fps))
    for i in range(shrink_frames):
        t = _ease_in_out_cubic((i + 1) / shrink_frames)
        left = full_box[0] + (card_box[0] - full_box[0]) * t
        top = full_box[1] + (card_box[1] - full_box[1]) * t
        w = full_box[2] + (card_box[2] - full_box[2]) * t
        h = full_box[3] + (card_box[3] - full_box[3]) * t
        radius = 15.0 * t
        leader_x1 = left + w / 2.0
        leader_y1 = top + h
        await clip.page.evaluate(
            """([left, top, w, h, radius, x1, y1]) => {
                const img = document.getElementById('leg-dest-preview');
                if (img) {
                    img.style.left = left + 'px';
                    img.style.top = top + 'px';
                    img.style.width = w + 'px';
                    img.style.height = h + 'px';
                    img.style.borderRadius = radius + 'px';
                }
                const line = document.getElementById('leg-dest-leader-line');
                if (line) {
                    line.setAttribute('x1', x1);
                    line.setAttribute('y1', y1);
                    line.setAttribute('x2', x1);
                    line.setAttribute('y2', y1);
                    line.setAttribute('opacity', '0');
                }
            }""",
            [left, top, w, h, radius, leader_x1, leader_y1],
        )
        png_bytes = await clip.page.screenshot(**_FRAME_SHOT)
        await clip.write_frame(png_bytes)

    # The line only draws in once the card has settled at its final
    # small size -- growing it DURING the shrink (card corner still
    # moving fast) read as a flickery diagonal streak, not a deliberate
    # callout.
    leader_grow_frames = max(1, int(0.3 * clip.fps))
    anchor_x = card_box[0] + card_w / 2.0
    anchor_y = card_box[1] + card_h
    # Same short-stub logic as the other leader line above (card settled at its final small size
    # here, so recomputed against THIS anchor): stop well short of the marker/label instead of
    # drawing across them.
    _leader_dx = marker_px[0] - anchor_x
    _leader_dy = leader_target_y - anchor_y
    _leader_dist = math.hypot(_leader_dx, _leader_dy)
    _leader_stub = min(_leader_dist, 40.0)
    if _leader_dist > 1e-6:
        leader_end_x = anchor_x + _leader_dx * (_leader_stub / _leader_dist)
        leader_end_y = anchor_y + _leader_dy * (_leader_stub / _leader_dist)
    else:
        leader_end_x, leader_end_y = anchor_x, anchor_y
    for i in range(leader_grow_frames):
        t = _ease_in_out_cubic((i + 1) / leader_grow_frames)
        await clip.page.evaluate(
            """([x2, y2, alpha]) => {
                const line = document.getElementById('leg-dest-leader-line');
                if (line) {
                    line.setAttribute('x2', x2);
                    line.setAttribute('y2', y2);
                    line.setAttribute('opacity', alpha);
                }
            }""",
            [
                anchor_x + (leader_end_x - anchor_x) * t,
                anchor_y + (leader_end_y - anchor_y) * t,
                t,
            ],
        )
        png_bytes = await clip.page.screenshot(**_FRAME_SHOT)
        await clip.write_frame(png_bytes)

    freeze_png = await clip.page.screenshot(**_FRAME_SHOT)
    for _ in range(max(1, int(freeze_sec * clip.fps))):
        await clip.write_frame(freeze_png)

    fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * clip.fps))
    for i in range(fade_frames):
        alpha = 1.0 - ((i + 1) / fade_frames)
        await clip.page.evaluate(
            """([alphaVal]) => {
                const img = document.getElementById('leg-dest-preview');
                if (img) img.style.opacity = alphaVal;
                const svg = document.getElementById('leg-dest-leader');
                if (svg) svg.style.opacity = alphaVal;
            }""",
            [alpha],
        )
        png_bytes = await clip.page.screenshot(**_FRAME_SHOT)
        await clip.write_frame(png_bytes)

    await clip.page.evaluate(
        """() => {
            const img = document.getElementById('leg-dest-preview');
            if (img) img.remove();
            const svg = document.getElementById('leg-dest-leader');
            if (svg) svg.remove();
        }"""
    )
    return True
