import { t } from "@lingui/core/macro";
import { Shape, validShape } from "./shapes";
import { Fill, Paint, validFill, validPaint } from "./paint";
// The page (docs/superpowers/plans/2026-12-09-page-layout.md): sections on the 16:9 frame (job_config `layout`) and the
// user-made banners (hud.json `custom…` cards). Everything here is in fractions of the frame; Python's rules are
// services/page_layout.py (sections) and services/hudtheme/layout.py (banners).

export type SectionKind = "pic" | "leg_video";
export type Fit = "cover" | "contain";
export type BannerAnim = "none" | "fade" | "slide";

export interface Box { x: number; y: number; w: number; h: number }
// Which part of its clip a "cover" section keeps: x, y place the window (0-1), zoom makes it smaller.
export interface Crop { x: number; y: number; zoom: number }
export const MAX_ZOOM = 4; // Python: services/page_layout.py
const validCrop = (c: unknown): c is Crop => {
  const { x, y, zoom } = (c ?? {}) as Crop;
  return [x, y].every((v) => typeof v === "number" && v >= 0 && v <= 1) && typeof zoom === "number" && zoom >= 1 && zoom <= MAX_ZOOM;
};
export interface Section extends Box { id: string; kind: SectionKind; z: number; fit?: Fit; crop?: Crop; shape?: Shape; paint?: Paint }
export type ItemType = "text" | "stop_number" | "mode_icon" | "counter" | "picture";
// A text item can show a stop's own words instead of typed ones.
export type TextSource = "place_name" | "recent_place" | "route_script" | "attraction_script" | "description" | "photo_credit" | "mode_name";
export type CounterSource = "distance_walked" | "distance_left" | "time_left" | "route_distance_left" | "route_time_left" | "elevation" | "stop_count" | "leg_distance" | "leg_time" | "next_stop" | "prev_stop" | "time_elapsed" | "progress" | "heading" | "heading_degrees" | "elevation_points";
// An item's box is in fractions of its banner.
export type ComponentType = `component:${string}`;
// An item's own look (Python: hudtheme/layout.py _style). `size` scales the automatic text size.
export interface ItemStyle { size?: number; weight?: 700 | 900; color?: string; fill?: Fill; shape?: Shape }
export interface Item extends Box { type: ItemType | ComponentType; text?: string; source?: CounterSource | TextSource; which?: "next" | "prev"; kinds?: StopKind[]; settings?: Record<string, unknown>; style?: ItemStyle }
const STYLE_KEYS: Record<keyof ItemStyle, (v: unknown) => boolean> = {
  size: (v) => typeof v === "number" && v >= 0.5 && v <= 2,
  weight: (v) => v === 700 || v === 900,
  color: (v) => typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v),
  fill: validFill,
  shape: validShape,
};
/** The item without the style values the video would refuse (an imported or hand-edited layout). */
function cleanStyle(item: Item): Item {
  const { style, ...rest } = item ?? ({} as Item);
  const kept = Object.entries(style && typeof style === "object" && !Array.isArray(style) ? style : {})
    .filter(([k, v]) => STYLE_KEYS[k as keyof ItemStyle]?.(v));
  return kept.length ? { ...rest, style: Object.fromEntries(kept) } : (rest as Item);
}
// A "component" add-on's entry (services/hudtheme/components.py): its default size is in fractions of the banner.
export interface ComponentInfo { id: string; name: string; label: string; width: number; height: number; settings: Record<string, import("../../hooks/useAddons").AddonSetting> }

export const newComponentItem = (c: ComponentInfo): Item => ({ type: `component:${c.id}`, x: 0.05, y: 0.1, w: c.width, h: c.height });
/** A stop's kind (hudtheme/model.wp_kind); a banner or item with `kinds` shows only for those. */
export type StopKind = "normal" | "stopby" | "closed";
/** The one-kind choice the editors offer: "all" = no `kinds`. */
export const kindChoice = (kinds?: StopKind[]): StopKind | "all" => (kinds?.length === 1 ? kinds[0] : "all");
export const kindsOf = (choice: StopKind | "all"): StopKind[] | undefined => (choice === "all" ? undefined : [choice]);
export const kindOptions = (): { value: StopKind | "all"; label: string }[] => [
  { value: "all", label: t`Every stop` }, { value: "normal", label: t`Normal stops` },
  { value: "stopby", label: t`Stop-bys` }, { value: "closed", label: t`Closed places` }];
export type BannerOn = "legs" | "stops" | "both" | "overview" | "ending" | "all"; // which clips show it ("both" = legs and stops)
export interface Banner extends Box { id: string; anim: BannerAnim; items: Item[]; style?: string; on?: BannerOn; kinds?: StopKind[]; shape?: Shape; paint?: Paint; decor?: string }
export interface PageLayout { sections: Section[] }
// The pages of the video that have their own layout: sections only where the clip is composed (legs, stops); banners on all four.
export type PageId = "overview" | "leg" | "stop" | "ending";
export type SectionPage = "leg" | "stop";
export const PAGES: PageId[] = ["overview", "leg", "stop", "ending"];
export const SECTION_PAGES: SectionPage[] = ["leg", "stop"];
export interface Page { sections: Record<SectionPage, Section[]>; banners: Banner[]; compass: Box | null; background?: Partial<Record<SectionPage, Fill>>; hidden?: string[]; template?: string }

const SHOWS_ON: Record<PageId, BannerOn[]> = { overview: ["overview", "all"], leg: ["legs", "both", "all"], stop: ["stops", "both", "all"], ending: ["ending", "all"] };
export const ON_OF_PAGE: Record<PageId, BannerOn> = { overview: "overview", leg: "legs", stop: "stops", ending: "ending" };
/** Whether a banner shows on a page (one with no `on` is a leg banner). */
export const onPage = (b: Banner, page: PageId) => SHOWS_ON[page].includes(b.on ?? "legs");
/** "both" and "all" banners have one place in hud.json, so moving one moves it on every page it shows on. */
export const isShared = (b: Banner) => b.on === "both" || b.on === "all";

/** The page's sections from the project's `layout`: `pages` first, else the older flat `sections` served both pages. */
export function pageSections(layout: { pages?: Partial<Record<SectionPage, { sections: Section[]; background?: Fill }>>; sections?: Section[] } | undefined): Record<SectionPage, Section[]> {
  // a shape the video would refuse (an imported or hand-edited one) is dropped: it would fail the whole render
  const clean = (sections: Section[] = []) => sections.map((s) => {
    const { shape, paint, crop, ...rest } = s;
    return { ...rest, ...(validShape(shape) ? { shape } : {}), ...(validPaint(paint) ? { paint } : {}), ...(validCrop(crop) ? { crop } : {}) };
  });
  if (layout?.pages) return { leg: clean(layout.pages.leg?.sections), stop: clean(layout.pages.stop?.sections) };
  return { leg: clean(layout?.sections), stop: clean(layout?.sections) };
}
/** The `layout` to save: only pages that have sections; undefined when none do. */
export function layoutFromPages(sections: Record<SectionPage, Section[]>, background: Page["background"] = {}) {
  const pages = Object.fromEntries(SECTION_PAGES.filter((p) => sections[p].length).map((p) => [p, { sections: sections[p], ...(background[p] ? { background: background[p] } : {}) }]));
  return Object.keys(pages).length ? { pages } : undefined;
}

/** The saved background fill of each page that has one. */
export function pageBackgrounds(layout: Parameters<typeof pageSections>[0]): NonNullable<Page["background"]> {
  return Object.fromEntries(SECTION_PAGES.flatMap((p) => { const fill = layout?.pages?.[p]?.background; return validFill(fill) ? [[p, fill]] : []; }));
}

// A banner's HTML decoration (Python: hudtheme/layout.py MAX_DECOR). It is shown and rendered with scripts and outside loads off.
export const MAX_DECOR = 100_000;
export const validDecor = (v: unknown): v is string => typeof v === "string" && v.length <= MAX_DECOR;
export const decorDoc = (html: string) => `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"><style>html,body{margin:0;height:100%;overflow:hidden}</style>${html}`;

export const MIN_SIZE = 0.02;
// A card's x / y / w / h in hud.json are px of the walking legs' artboard: 600 high, 16:9 wide. The overview and the ending
// draw on one 568 high (hudtheme/layout.py OVERVIEW_HEIGHT), so a banner that shows only there is read on that one.
export const ARTBOARD = { w: (600 * 16) / 9, h: 600 };
const boardOf = (on: unknown) => { const h = on === "overview" || on === "ending" ? 568 : 600; return { w: (h * 16) / 9, h }; };
export const CUSTOM_PREFIX = "custom";
const SNAP = 0.012;
const DEFAULT_BANNER = { w: 276, h: 80 };

export const SIDE_BY_SIDE: Section[] = [
  { id: "pic", kind: "pic", x: 0, y: 0, w: 0.5, h: 1, z: 0, fit: "cover" },
  { id: "leg", kind: "leg_video", x: 0.5, y: 0, w: 0.5, h: 1, z: 0, fit: "cover" },
];

/** The items that draw text of their own, so size, weight and color apply. */
export const hasText = (type: Item["type"]) => type === "text" || type === "counter" || type === "stop_number";

export const ITEM_TYPES: ItemType[] = ["text", "counter", "stop_number", "mode_icon", "picture"];
export const TEXT_SOURCES: TextSource[] = ["place_name", "recent_place", "route_script", "attraction_script", "description", "photo_credit", "mode_name"];
export const COUNTER_SOURCES: CounterSource[] = ["distance_left", "distance_walked", "time_left", "route_distance_left", "route_time_left", "stop_count", "elevation", "leg_distance", "leg_time", "next_stop", "prev_stop", "time_elapsed", "progress", "heading", "heading_degrees", "elevation_points"];

/** A new item for a banner `ratio` px wide per px high (the stop number and the icon are squares). */
export function newItem(type: ItemType, ratio: number): Item {
  const square = Math.min(0.9, 0.8 / Math.max(ratio, 0.1));
  switch (type) {
    case "text": return { type, text: "Text", x: 0.05, y: 0.15, w: 0.5, h: 0.7 };
    case "counter": return { type, source: "distance_left", x: 0.05, y: 0.15, w: 0.4, h: 0.7 };
    case "picture": return { type, x: 0.05, y: 0.1, w: Math.min(0.9, 0.8 * 1.45 / Math.max(ratio, 0.1)), h: 0.8 };
    default: return { type, x: 0.05, y: 0.1, w: square, h: 0.8 };
  }
}

/** Empty margin around each card picture, in board px at scale 1 (`render.PAD`). */
const CARD_PAD = 24;
const round = (n: number) => Math.round(n * 1e4) / 1e4;

/** The box kept inside the frame and at least MIN_SIZE big. */
export function clampBox(b: Box): Box {
  const w = Math.min(1, Math.max(MIN_SIZE, b.w));
  const h = Math.min(1, Math.max(MIN_SIZE, b.h));
  return { x: round(Math.min(1 - w, Math.max(0, b.x))), y: round(Math.min(1 - h, Math.max(0, b.y))), w: round(w), h: round(h) };
}

/** Edges within SNAP of the frame's edges or of another box's edges move onto them. `moved`: "move" keeps the size; "resize" moves only the far edges. */
export function snapBox(b: Box, others: Box[], how: "move" | "resize" = "move"): Box {
  const xs = [0, 1, ...others.flatMap((o) => [o.x, o.x + o.w])];
  const ys = [0, 1, ...others.flatMap((o) => [o.y, o.y + o.h])];
  const near = (v: number, targets: number[]) => targets.find((t) => Math.abs(t - v) <= SNAP);
  let { x, y, w, h } = b;
  const right = near(x + w, xs);
  const bottom = near(y + h, ys);
  if (how === "resize") {
    if (right !== undefined) w = right - x;
    if (bottom !== undefined) h = bottom - y;
    return clampBox({ x, y, w, h });
  }
  const left = near(x, xs);
  const top = near(y, ys);
  if (left !== undefined) x = left;
  else if (right !== undefined) x = right - w;
  if (top !== undefined) y = top;
  else if (bottom !== undefined) y = bottom - h;
  return clampBox({ x, y, w, h });
}

export function newId(prefix: string, taken: string[]): string {
  for (let n = 1; ; n++) if (!taken.includes(`${prefix}${n}`)) return `${prefix}${n}`;
}

/** Whether a banner is on the editor's view of one stop kind ("all" = every banner). */
export const forKind = (b: Banner, kind: StopKind | "all") => kind === "all" || !b.kinds?.length || b.kinds.includes(kind);

/** The page with box `id` one step toward the front (+1) or the back (-1). Banners paint in list order (that is hud.json's
 * layout order), among those this page shows; sections by `z`. The same page when it is already at that end. */
export function reorder(page: Page, on: PageId, id: string, by: 1 | -1, kind: StopKind | "all" = "all"): Page {
  if (page.banners.some((b) => b.id === id)) {
    const here = page.banners.filter((b) => onPage(b, on) && forKind(b, kind));
    const other = here[here.findIndex((b) => b.id === id) + by];
    if (!other) return page;
    const banners = [...page.banners];
    const a = banners.findIndex((b) => b.id === id), z = banners.indexOf(other);
    [banners[a], banners[z]] = [banners[z], banners[a]];
    return { ...page, banners };
  }
  if (on !== "leg" && on !== "stop") return page;
  const order = [...page.sections[on]].sort((a, b) => a.z - b.z);
  const at = order.findIndex((s) => s.id === id), to = at + by;
  if (at < 0 || !order[to]) return page;
  [order[at], order[to]] = [order[to], order[at]];
  return { ...page, sections: { ...page.sections, [on]: order.map((s, z) => ({ ...s, z })) } };
}

/** The other section page made to look like `from`: its sections and background, and copies of `from`'s own banners in
 * place of its own. Banners already on both pages are left alone. */
export function copyPage(page: Page, from: SectionPage): Page {
  const to: SectionPage = from === "leg" ? "stop" : "leg";
  const kept = page.banners.filter((b) => b.on === undefined ? to !== "leg" : b.on !== ON_OF_PAGE[to]);
  const taken = kept.map((b) => b.id);
  const copies = page.banners.filter((b) => (b.on ?? "legs") === ON_OF_PAGE[from]).map((b) => {
    const id = newId(CUSTOM_PREFIX, taken);
    taken.push(id);
    return { ...b, id, on: ON_OF_PAGE[to] };
  });
  return { ...page, sections: { ...page.sections, [to]: page.sections[from] }, background: { ...page.background, [to]: page.background?.[from] }, banners: [...kept, ...copies] };
}

// --- hud.json <-> banners ---------------------------------------------------------------------------------------

type Entry = Record<string, unknown>;
const num = (v: unknown, fallback: number) => (typeof v === "number" && Number.isFinite(v) ? v : fallback);

/** The `custom…` cards of a parsed hud.json as banners (top-left of their anchor, whatever the anchor was). */
export function bannersFromHud(hud: unknown): Banner[] {
  const layout = (hud as { layout?: Record<string, Entry> } | null)?.layout ?? {};
  return Object.entries(layout)
    .filter(([id, e]) => id.startsWith(CUSTOM_PREFIX) && e && typeof e === "object")
    .map(([id, e]) => {
      const scale = num(e.scale, 1);
      const w = num(e.w, DEFAULT_BANNER.w) * scale;
      const h = num(e.h, DEFAULT_BANNER.h) * scale;
      const board = boardOf(e.on);
      const [vertical, horizontal] = String(e.anchor ?? "top-left").split("-");
      const dx = num(e.x, 16);
      const dy = num(e.y, 14);
      const x = horizontal === "right" ? board.w - w - dx : horizontal === "center" ? (board.w - w) / 2 + dx : dx;
      const y = vertical === "bottom" ? board.h - h - dy : vertical === "middle" ? (board.h - h) / 2 + dy : dy;
      const anim = e.anim === "fade" || e.anim === "slide" ? e.anim : "none";
      return { id, anim, items: Array.isArray(e.items) ? (e.items as Item[]).map(cleanStyle) : [],
        ...(typeof e.style === "string" && e.style !== "default" ? { style: e.style } : {}),
        ...(e.on && e.on !== "legs" ? { on: e.on as BannerOn } : {}),
        ...(Array.isArray(e.kinds) && e.kinds.length ? { kinds: e.kinds as StopKind[] } : {}), ...(validShape(e.shape) ? { shape: e.shape } : {}), ...(validPaint(e.paint) ? { paint: e.paint } : {}), ...(validDecor(e.decor) ? { decor: e.decor } : {}), ...clampBox({ x: x / board.w, y: y / board.h, w: w / board.w, h: h / board.h }) };
    });
}

// The compass is its own element of the leg page (not a banner): hud.layout.compass, a card of 84 x 114 artboard px at scale 1,
// anchored top-right by default. With the page layout on it is drawn beside the leg video and turns with the walker.
const COMPASS_SIZE = { w: 84, h: 114 };
/** The compass's box on the leg page, or null when the layout hides it. */
export function compassFromHud(hud: unknown): Box | null {
  const e = ((hud as { layout?: Record<string, Entry> } | null)?.layout?.compass ?? {}) as Entry;
  if (e.show === false) return null;
  const scale = num(e.scale, 1);
  const w = COMPASS_SIZE.w * scale, h = COMPASS_SIZE.h * scale;
  const board = boardOf("legs");
  const [vertical, horizontal] = String(e.anchor ?? "top-right").split("-");
  const dx = num(e.x, 16), dy = num(e.y, 122);
  const x = horizontal === "right" ? board.w - w - dx : horizontal === "center" ? (board.w - w) / 2 + dx : dx;
  const y = vertical === "bottom" ? board.h - h - dy : vertical === "middle" ? (board.h - h) / 2 + dy : dy;
  return clampBox({ x: x / board.w, y: y / board.h, w: w / board.w, h: h / board.h });
}
export function hudWithCompass(hud: Record<string, unknown>, box: Box | null): Record<string, unknown> {
  const board = boardOf("legs");
  const { show: _show, anchor: _anchor, x: _x, y: _y, ...rest } = ((hud.layout as Record<string, Entry> | undefined)?.compass ?? {}) as Entry;
  const compass = box ? { ...rest, anchor: "top-left", x: Math.round(box.x * board.w), y: Math.round(box.y * board.h) } : { ...rest, show: false };
  return { ...hud, layout: { ...((hud.layout as Record<string, Entry>) ?? {}), compass } };
}

// Where the leg video's own cards sit by default (hudtheme/layout.py DEFAULTS, sizes from hudtheme/cards.py), drawn as locked ghosts so a banner is not dropped on them.
// shortcut: "remaining" is 276 wide (no picture); with a picture the card is 372, when that matters measure it from the card itself.
const GHOST_CARDS = [
  { id: "next", name: "next", anchor: "top-left", x: 16, y: 14, scale: 1.15, w: 366, h: 104 },
  { id: "remaining", name: "remaining", anchor: "top-right", x: 16, y: 14, scale: 1.25, w: 276, h: 76 },
  { id: "leg_banner", name: "leg_banner", anchor: "bottom-right", x: 16, y: 14, scale: 1.55, w: 276, h: 76 },
];
/** The leg video's own cards as boxes on the leg page (hud.layout overrides honored, a card turned off is left out). */
export function ghostCardsFromHud(hud: unknown): (Box & { id: string })[] {
  const layout = ((hud as { layout?: Record<string, Entry> } | null)?.layout ?? {}) as Record<string, Entry>;
  const board = boardOf("legs");
  return GHOST_CARDS.flatMap((c) => {
    const e = layout[c.name] ?? {};
    if (e.show === false) return [];
    const scale = num(e.scale, c.scale);
    const w = c.w * scale, h = c.h * scale;
    const [vertical, horizontal] = String(e.anchor ?? c.anchor).split("-");
    const dx = num(e.x, c.x), dy = num(e.y, c.y);
    const x = horizontal === "right" ? board.w - w - dx : horizontal === "center" ? (board.w - w) / 2 + dx : dx;
    const y = vertical === "bottom" ? board.h - h - dy : vertical === "middle" ? (board.h - h) / 2 + dy : dy;
    return [{ id: c.id, ...clampBox({ x: x / board.w, y: y / board.h, w: w / board.w, h: h / board.h }) }];
  });
}

// The leg video's own cards (hudtheme/themed_leg.py CARDS): hidden when the person lays out the leg with banners alone. Not the compass: it is its own element.
export const LEG_CARDS = ["next", "leg_banner", "leg_rail", "remaining"];
export const builtinShown = (hud: Record<string, unknown> | null) => !LEG_CARDS.every((n) => ((hud?.layout as Record<string, { show?: boolean }> | undefined)?.[n])?.show === false);
export function hudWithBuiltin(hud: Record<string, unknown>, shown: boolean): Record<string, unknown> {
  const layout = { ...((hud.layout as Record<string, Record<string, unknown>>) ?? {}) };
  for (const n of LEG_CARDS) {
    const { show: _was, ...rest } = layout[n] ?? {};
    if (shown) { if (Object.keys(rest).length) layout[n] = rest; else delete layout[n]; } else layout[n] = { ...rest, show: false };
  }
  return { ...hud, layout };
}

/** `hud` with a leg card's place as the default for new videos: its box in px of the 1080-high frame becomes a top-left anchor and offsets on the leg board (the picture sits `CARD_PAD` board px x scale x text size up and left of the card body the layout places: `themed_leg.write_banners` draws at x - pad); `scale` follows a resize (width against the drawn width). */
export function hudWithCardBox(hud: Record<string, unknown>, name: string, box: { x: number; y: number; width: number; drawnWidth: number; hidden?: boolean }): Record<string, unknown> {
  const layout = { ...((hud.layout as Record<string, Entry>) ?? {}) };
  const { show: _was, ...rest } = layout[name] ?? {};
  const k = boardOf("legs").h / 1080;
  const scale = num(rest.scale, GHOST_CARDS.find((c) => c.name === name)?.scale ?? 1);
  const resized = box.drawnWidth > 0 && box.width !== box.drawnWidth ? round(scale * (box.width / box.drawnWidth)) : scale;
  const pad = CARD_PAD * resized * (num(hud.text_scale, 1) || 1);
  layout[name] = {
    ...rest, anchor: "top-left", x: Math.round(box.x * k + pad), y: Math.round(box.y * k + pad),
    ...(resized !== scale ? { scale: resized } : {}),
    ...(box.hidden ? { show: false } : {}),
  };
  return { ...hud, layout };
}

/** `hud` with its `custom…` cards replaced by `banners`; every other key and card is kept as it was. */
export function hudWithBanners(hud: Record<string, unknown>, banners: Banner[]): Record<string, unknown> {
  const layout = Object.fromEntries(Object.entries((hud.layout as Record<string, Entry>) ?? {}).filter(([id]) => !id.startsWith(CUSTOM_PREFIX)));
  for (const b of banners) {
    const board = boardOf(b.on);
    layout[b.id] = {
      anchor: "top-left", x: Math.round(b.x * board.w), y: Math.round(b.y * board.h),
      w: Math.round(b.w * board.w), h: Math.round(b.h * board.h), scale: 1,
      ...(b.anim !== "none" ? { anim: b.anim } : {}), ...(b.style && b.style !== "default" ? { style: b.style } : {}), ...(b.on && b.on !== "legs" ? { on: b.on } : {}), ...(b.kinds?.length ? { kinds: b.kinds } : {}), ...(b.shape ? { shape: b.shape } : {}), ...(b.paint ? { paint: b.paint } : {}), ...(b.decor ? { decor: b.decor } : {}), items: b.items,
    };
  }
  return { ...hud, layout };
}

// --- layout template files (.navilayout.json): the sections and banners of one project, to import into another ----------
export const TEMPLATE_FORMAT = "navivi-page-layout";
export const TEMPLATE_EXT = "navilayout.json";

/** The page as a template file's text. It carries layout only: not the project's theme, colors or text. */
export function templateText(page: Page): string {
  const off = Object.fromEntries((page.hidden ?? []).map((id) => [id, { show: false }]));
  const hud = hudWithBanners(page.compass ? hudWithCompass({ layout: off }, page.compass) : { layout: off }, page.banners);
  return JSON.stringify({ format: TEMPLATE_FORMAT, version: 1, layout: layoutFromPages(page.sections, page.background) ?? {}, hud: { layout: hud.layout } }, null, 2);
}

/** A template file's text as a page, or the reason it is not one. */
export function pageFromTemplate(text: string): Page | string {
  let data: { format?: string; version?: number; layout?: Parameters<typeof pageSections>[0]; hud?: { layout?: unknown } };
  try { data = JSON.parse(text); } catch { return "This file is not a page layout."; }
  if (!data || data.format !== TEMPLATE_FORMAT) return "This file is not a page layout.";
  if (typeof data.version !== "number" || data.version > 1) return "This page layout is from a newer version of Navivi.";
  const hud = { layout: data.hud?.layout && typeof data.hud.layout === "object" ? data.hud.layout : {} };
  const hidden = hiddenCards(hud);
  return { sections: pageSections(data.layout), background: pageBackgrounds(data.layout), banners: bannersFromHud(hud), compass: compassFromHud(hud), ...(hidden.length ? { hidden } : {}) };
}

/** The theme's own cards a hud turns off (the banners and the compass have their own place on the page). */
export const hiddenCards = (hud: unknown): string[] =>
  Object.entries((hud as { layout?: Record<string, Entry> } | null)?.layout ?? {})
    .filter(([id, e]) => !id.startsWith(CUSTOM_PREFIX) && id !== "compass" && e?.show === false)
    .map(([id]) => id)
    .sort();

/** `hud` with exactly the cards `ids` hidden: one that was hidden and is not in `ids` shows again. */
export function hudWithHidden(hud: Record<string, unknown>, ids: string[]): Record<string, unknown> {
  const layout = { ...((hud.layout as Record<string, Entry>) ?? {}) };
  for (const id of hiddenCards(hud)) {
    const { show: _was, ...rest } = layout[id];
    if (Object.keys(rest).length) layout[id] = rest; else delete layout[id];
  }
  for (const id of ids) layout[id] = { ...layout[id], show: false };
  return { ...hud, layout };
}

/** `hud` with the leg cards of a template that says "replace_legs": they take the place of the project's own leg banners. */
function hudWithLegCards(hud: Record<string, unknown>, cards: Record<string, Entry>): Record<string, unknown> {
  const layout = Object.fromEntries(Object.entries((hud.layout ?? {}) as Record<string, Entry>)
    .filter(([id, e]) => !id.startsWith(CUSTOM_PREFIX) || (e.on ?? "legs") !== "legs")
    .map(([id, e]) => [id, id.startsWith(CUSTOM_PREFIX) && e.on === "both" ? { ...e, on: "stops" } : e]));
  return { ...hud, layout: { ...layout, ...cards } };
}

/** `hud` with a theme add-on's template laid in: its banners, and the cards it replaces hidden. Left as it is when the
 * project has a banner of its own (an empty one does not count) or the template cannot be read. */
export function hudWithTemplate(hud: Record<string, unknown>, text: string): Record<string, unknown> {
  const own = (hud.layout ?? {}) as Record<string, Entry>;
  try {
    const template = JSON.parse(text);
    if (template?.format === TEMPLATE_FORMAT && template.hud?.replace_legs) return hudWithLegCards(hud, template.hud.layout ?? {});
  } catch { /* told below */ }
  const drawn = ([id, e]: [string, Entry]) => id.startsWith(CUSTOM_PREFIX) && !!((e.items as unknown[] | undefined)?.length || e.paint || e.shape || e.decor || e.style);
  if (Object.entries(own).some(drawn)) return hud;
  const page = pageFromTemplate(text);
  if (typeof page === "string") {
    console.warn("Theme layout not applied:", page);
    return hud;
  }
  const out = hudWithBanners(hud, page.banners);
  const layout = out.layout as Record<string, Entry>;
  const cards = (JSON.parse(text).hud?.layout ?? {}) as Record<string, Entry>;
  for (const [id, entry] of Object.entries(cards)) {
    if (!id.startsWith(CUSTOM_PREFIX) && entry?.show === false) layout[id] = { ...layout[id], show: false };
  }
  return out;
}
