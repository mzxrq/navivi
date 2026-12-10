# Shapes for banners and page sections

## Intent
Banners and sections in Page layout can only be rectangles. The user wants circles, pentagons and angled shapes:
pick a ready-made shape, then adjust it by dragging its corners.

## Goals
- Shapes: rectangle, rounded, circle / oval, polygon (3-8 sides), slanted.
- Drag any corner of a polygon afterwards. Picking a shape again resets the corners.
- Banners and sections both. The editor shows the shape; the video matches it.

## Not in this version
- The compass card.
- Curved edges, adding or removing single corners (pick another side count instead).
- Rotating the whole box (drag the corners instead).
- Moving banner items or text automatically to stay inside the shape.

## Approaches
- A, ready-made shapes with sliders: quick and even, but no one-off shapes.
- B, free corner dragging: any shape, but easy to get crooked and no circle.
- **Chosen: both.** A writes the corners, B edits the same corners, so it is one stored model.

## Stored model
Optional `shape` on a section (`job_config.json` `layout`) and on a banner (`hud.json` card). Missing = rectangle,
so old projects and layout files are unchanged. Coordinates are fractions of the box, so resizing keeps the shape.

- `{"kind": "ellipse"}`
- `{"kind": "polygon", "points": [[x, y], ...], "round": r}` with 3-8 points, each 0-1, and `round` 0-0.5 of the
  box's shorter side. "Rounded" is the four box corners with `round` > 0.

Bad shapes: a section raises like other bad section values; a banner warns and stays a rectangle.

## Where it changes
- Editor: a shape picker with corner roundness / slant / sides in the side panel of `PageLayoutEditor`; drag handles
  on the selected box's corners; the outline drawn with CSS `clip-path` there and in `BannerItemsEditor`.
- `pageModel.ts`: `shape` on sections and banners, kept through `bannersFromHud` / `hudWithBanners` (and so templates).
- `page_layout.py` and `hudtheme/layout.py`: validate and keep `shape`.
- Banners: they are HTML cards, so the panel is clipped in the card's own markup. Banner picture caches must include
  the shape.
- Sections: `page_compose.py` makes a mask image and merges it onto the section's picture before placing it.
  Outside the shape you see what is under it: a lower section, otherwise black.

## Behavior to know
- Items and text in a cut-off corner are cut off. The items editor shows the outline so this is visible.
- A slanted split between pictures and map = two overlapping sections with matching slanted edges. Corners do not
  snap to each other in this version.
- A leg is still rendered for its box, so the route can reach into a cut-off corner.

## Left to the builder
Control layout, handle styling, mask anti-aliasing, how a card style's border follows the shape.

## Checks
Validation tests for both loaders, a compose test for the mask, `pageModel` round-trip test, new strings with `ja`.
