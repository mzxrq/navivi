# Color, gradient, outline, shadow and tint in Page layout

## Intent
Let the user style banners and sections like in a design app, with the few properties that show up well in a video.
Follows the box shapes work (`2026-12-11-box-shapes-design.md`); every property follows the box's shape.

## What can be set

| | Fill | Outline | Shadow | Tint |
|---|---|---|---|---|
| Banner | yes | yes | yes | no |
| Leg video / pictures section | no | yes | yes | yes |
| Page background (leg, stop) | yes | no | no | no |

- Fill: one color, or two colors and an angle.
- Outline: color and width (0 = none).
- Shadow: on or off.
- Tint: a gradient over the video or picture: color, edge it starts from (bottom, top, left, right), how far it
  reaches (share of the box), strength. It fades from that strength at the edge to nothing.

Unset means today's look: banners follow the theme (with their shadow), sections have none of these, the page
background is black.

## Not in this version
Multi-stop gradients, opacity of a whole box, adjustable shadow offset / blur / color, tint on banners, styling the
compass or the items inside a banner.

## Approaches
- **Draw extra picture layers with PIL and stack them with ffmpeg** (sections, background); CSS in the card (banners).
  Same method as the shape mask, so shapes work for free. **Chosen.**
- ffmpeg filters only (`gradients`, `drawbox`): fewer files, but rectangles only.
- Render the whole page in the browser: everything is CSS, but every video frame would go through screenshots, far
  slower.

## Stored model
Optional `paint` on a section (`job_config.json` `layout`) and on a banner (`hud.json` card). Not `style`: banners
already use that for the card design name.

`paint: { fill?, stroke?, shadow?, tint? }`
- `fill: { color, color2?, angle? }`  (angle in degrees, 0 = left to right, 90 = top to bottom)
- `stroke: { color, width }`  (width in px of a 1080-high frame, 0-40)
- `shadow: boolean`
- `tint: { color, from, size, strength }`  (size and strength 0-1)

Page background: `layout.pages.<page>.background`, a `fill`. It applies to pages that have sections.
Colors are `#rrggbb`. Python and TypeScript refuse the same values, as for shapes: a bad section value fails the
render, so import drops it; a bad banner value warns and is ignored.

## Where it changes
- Editor: a Paint group under Shape in the side panel; the background in the panel when nothing is selected; the
  board previews all of it.
- `pageModel.ts`: keep `paint` and `background` through load, save and template files.
- `page_layout.py`, `hudtheme/layout.py`: validate and keep.
- `page_compose.py`: background picture instead of black; per section shadow under, tint over, outline on top.
- Banner card template: fill, outline and shadow from `paint`.

## Left to the builder
Control layout, the color input, shadow values, layer file names.

## Checks
Validation tests on both sides, a composed-frame pixel test per layer, a card test, template round-trip, `ja` strings.
