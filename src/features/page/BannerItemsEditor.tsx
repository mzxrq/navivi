import { CSSProperties, useEffect, useState } from "react";
import { Rnd } from "react-rnd";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Plus, Trash2 } from "../../components/ui/icons";
import { Dialog, dialogButton, dialogInput } from "../../components/ui/Dialog";
import { Select } from "../../components/ui/Select";
import { AddonSettingsForm } from "../../components/ui/settings/AddonSettingsForm";
import { callSidecar } from "../../services/sidecar";
import { kindChoice, kindOptions, kindsOf, StopKind, ARTBOARD, hasText, Banner, COUNTER_SOURCES, ComponentInfo, CounterSource, ITEM_TYPES, Item, ItemType, TEXT_SOURCES, TextSource, newComponentItem, newItem, snapBox } from "./pageModel";
import { ShapeOutline } from "./ShapeOutline";
import { ItemStyleControls } from "./ItemStyleControls";
import { Fill, fillCss, textOn } from "./paint";
import { outline } from "./shapes";

const CANVAS_W = 540;
const addButton =
  "h-8 px-2.5 flex items-center gap-1.5 rounded-lg text-[12px] text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors";

const typeName = (type: Item["type"]) => {
  switch (type as ItemType) {
    case "text": return t`Text`;
    case "counter": return t`Counter`;
    case "stop_number": return t`Stop number`;
    case "mode_icon": return t`Travel mode icon`;
    case "picture": return t`Picture`;
    default: return String(type);
  }
};
const sourceName = (s: CounterSource) => {
  switch (s) {
    case "distance_left": return t`Distance left`;
    case "distance_walked": return t`Distance walked`;
    case "time_left": return t`Time left`;
    case "route_distance_left": return t`Distance left (whole route)`;
    case "route_time_left": return t`Time left (whole route)`;
    case "stop_count": return t`Stops passed`;
    case "elevation": return t`Elevation`;
    case "leg_distance": return t`Leg distance`;
    case "leg_time": return t`Leg time`;
    case "next_stop": return t`Next stop name`;
    case "prev_stop": return t`Previous stop name`;
    case "time_elapsed": return t`Time elapsed`;
    case "progress": return t`Progress (%)`;
    case "heading": return t`Heading (letter)`;
    case "heading_degrees": return t`Heading (degrees)`;
    case "elevation_points": return t`Elevation profile (for charts)`;
  }
};
const textSourceName = (s: TextSource | "typed") => {
  switch (s) {
    case "typed": return t`Typed text`;
    case "place_name": return t`Place name`;
    case "recent_place": return t`Recent place name`;
    case "route_script": return t`Route script (arriving narration)`;
    case "attraction_script": return t`Attraction script`;
    case "description": return t`Place description`;
    case "photo_credit": return t`Photo credit`;
    case "mode_name": return t`Travel mode`;
  }
};
const sample: Record<CounterSource, string> = {
  distance_left: "2.0 km", distance_walked: "0 m", time_left: "30 min", route_distance_left: "21.6 km", route_time_left: "3 h 13 min", stop_count: "0", elevation: "12 m",
  leg_distance: "1.3 km", leg_time: "27 min", next_stop: "Next stop", prev_stop: "Previous stop",
  time_elapsed: "12 min", progress: "45", heading: "E", heading_degrees: "90", elevation_points: "…",
};
const label = (i: Item, parts: ComponentInfo[]) => (i.type === "stop_number" ? "1" : i.type.startsWith("component:") ? parts.find((c) => `component:${c.id}` === i.type)?.label ?? i.type : i.type === "text" ? (i.source ? textSourceName(i.source as TextSource) : i.text || "…") : i.type === "counter" ? sample[(i.source as CounterSource | undefined) ?? "distance_left"] : typeName(i.type));

const SCRIPT_SOURCES = ["route_script", "attraction_script", "description", "photo_credit"];

/** An item as the video's template draws it (custom/default.html, cards.py _item_css); `w`, `h` in artboard px, `k` canvas px per artboard px.
 * shortcut: a script is sized as 120 characters and long text is not shrunk to fit; render a preview when that matters. */
function lookOf(item: Item, text: string, w: number, h: number, k: number, under: Fill | undefined): CSSProperties {
  const { size = 1, weight, color, fill, shape } = item.style ?? {};
  const script = item.type === "text" && SCRIPT_SOURCES.includes(item.source ?? "");
  const pin = Math.min(w, h);
  const auto = item.type === "stop_number" ? pin * 0.45 : script ? Math.min(Math.max(Math.sqrt((w * h) / (120 * 1.7)), 10), h * 0.6) : h * 0.6;
  // one line, shrunk to the box like the video's `.fit`: about 1 em for a Japanese character, 0.6 for others
  const ems = [...text].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 1 : 0.6), 0);
  const font = script || item.type === "stop_number" ? auto * size : Math.min(auto * size, Math.max(w / Math.max(ems, 1), auto * 0.55));
  const behind = fill ?? under;
  const [bw, bh] = item.type === "stop_number" ? [pin, pin] : [w, h];
  return {
    ...(hasText(item.type) ? { fontSize: font * k, fontWeight: weight ?? (script ? 700 : 900), lineHeight: 1.25, whiteSpace: script ? "normal" : "nowrap" } : {}),
    color: (hasText(item.type) ? color : undefined) ?? (behind ? textOn(behind) : undefined),
    background: fill ? fillCss(fill) : undefined,
    width: bw * k, height: bh * k,
    clipPath: shape ? `polygon(${outline(shape, bw * k, bh * k).map(([x, y]) => `${x}px ${y}px`).join(",")})` : undefined,
  };
}

/** The items inside one banner: text, counters (numbers that roll over the leg), the stop number, the mode icon, the stop's picture. */
/** `plain`: typed text only, for a timeline overlay, which has no stop or leg to take words or numbers from. */
export function BannerItemsEditor({ banner, plain, onDone, onClose }: { banner: Banner; plain?: boolean; onDone: (items: Item[]) => void; onClose: () => void }) {
  const [items, setItems] = useState<Item[]>(banner.items);
  const [selected, setSelected] = useState<number | null>(null);
  const [parts, setParts] = useState<ComponentInfo[]>([]); // "component" add-ons
  useEffect(() => {
    let live = true;
    callSidecar<{ components: ComponentInfo[] }>("components_list").then((r) => { if (live && r.success) setParts(r.components); });
    return () => { live = false; };
  }, []);
  const bw = banner.w * ARTBOARD.w;
  const bh = banner.h * ARTBOARD.h;
  const W = CANVAS_W;
  const H = (W * bh) / bw;
  const item = selected === null ? undefined : items[selected];
  const patch = (at: number, p: Partial<Item>) => setItems((all) => all.map((it, i) => (i === at ? { ...it, ...p } : it)));

  return (
    <Dialog
      title={<Trans>Banner items</Trans>}
      subtitle={plain ? undefined : <Trans>Counters roll over the leg; with the page layout on they show where the leg starts.</Trans>}
      width="w-[880px]"
      zoom={false}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={dialogButton.secondary} onClick={onClose}><Trans>Cancel</Trans></button>
          <button type="button" className={dialogButton.primary} onClick={() => onDone(items.map(({ style, ...it }) => (style ? { ...it, style } : it)))}><Trans>Done</Trans></button>
        </>
      }
    >
      <div className="flex flex-wrap gap-1 mb-3">
        {ITEM_TYPES.filter((type) => !plain || type === "text").map((type) => (
          <button key={type} type="button" className={addButton} onClick={() => { setItems((all) => [...all, newItem(type, bw / bh)]); setSelected(items.length); }}>
            <Plus className="size-3.5" />{typeName(type)}
          </button>
        ))}
        {!plain && parts.map((c) => (
          <button key={c.id} type="button" className={addButton} onClick={() => { setItems((all) => [...all, newComponentItem(c)]); setSelected(items.length); }}>
            <Plus className="size-3.5" />{c.label}
          </button>
        ))}
      </div>
      <div className="flex gap-4 items-start">
      <div className="flex-1 min-w-0">
      <div className="flex justify-center rounded-lg bg-zinc-100 dark:bg-zinc-950/60 p-3 overflow-auto" onMouseDown={(e) => e.target === e.currentTarget && setSelected(null)}>
        <div className={`relative shrink-0 bg-navi/10 ${banner.shape ? "" : "rounded-lg border-2 border-navi"}`} style={{ width: W, height: H, ...(banner.paint?.fill ? { background: fillCss(banner.paint.fill) } : {}) }} data-testid="banner-canvas">
          {items.map((it, at) => (
            <Rnd
              key={at}
              bounds="parent"
              size={{ width: it.w * W, height: it.h * H }}
              position={{ x: it.x * W, y: it.y * H }}
              minWidth={0.02 * W}
              minHeight={0.02 * H}
              onMouseDown={() => setSelected(at)}
              onDragStop={(_e, d) => {
                // a plain click must not snap; return nothing, as `false` keeps react-draggable dragging
                if (Math.abs(d.x - it.x * W) >= 1 || Math.abs(d.y - it.y * H) >= 1) patch(at, snapBox({ ...it, x: d.x / W, y: d.y / H }, items.filter((_, i) => i !== at)));
              }}
              onResizeStop={(_e, _dir, ref, _delta, pos) => patch(at, snapBox({ x: pos.x / W, y: pos.y / H, w: ref.offsetWidth / W, h: ref.offsetHeight / H }, items.filter((_, i) => i !== at), "resize"))}
              className={`border rounded-md border-zinc-400 text-zinc-800 dark:text-zinc-100 select-none ${it.style?.fill || it.style?.shape || banner.paint?.fill ? "" : "bg-white/70 dark:bg-white/10"} ${selected === at ? "ring-2 ring-navi" : ""}`}
            >
              {/* the look is on an inner box, so a clipped shape never cuts the resize handles or the selection ring */}
              <div className="w-full h-full flex items-center justify-center overflow-hidden">
                <div className="flex items-center justify-center overflow-hidden text-center shrink-0 text-[12px]" style={lookOf(it, label(it, parts), it.w * (bw - 6), it.h * (bh - 6), W / bw, banner.paint?.fill)}>
                  {label(it, parts)}
                </div>
              </div>
            </Rnd>
          ))}
          {banner.shape && <div className="absolute inset-0 z-10 pointer-events-none text-navi"><ShapeOutline shape={banner.shape} w={W} h={H} dimOutside /></div>}
        </div>
      </div>
      <div className="min-h-[68px]">
      {item && selected !== null && (
        <div className="mt-3 flex items-end gap-2">
          {item.type === "text" && (
            <>
              {!plain && <div className="w-56 text-[11px] text-zinc-500">
                <Trans>Shows</Trans>
                <Select<TextSource | "typed"> label={t`Shows`} value={(item.source as TextSource | undefined) ?? "typed"} onChange={(v) => patch(selected, { source: v === "typed" ? undefined : v })} options={(["typed", ...TEXT_SOURCES] as const).map((x) => ({ value: x, label: textSourceName(x) }))} />
              </div>}
              {!item.source && (
                <label className="flex-1 text-[11px] text-zinc-500">
                  <Trans>Text</Trans>
                  <input className={dialogInput} value={item.text ?? ""} onChange={(e) => patch(selected, { text: e.target.value })} />
                </label>
              )}
            </>
          )}
          {item.type === "counter" && (
            <div className="flex-1 text-[11px] text-zinc-500">
              <Trans>Shows</Trans>
              <Select<CounterSource> label={t`Shows`} value={(item.source as CounterSource | undefined) ?? "distance_left"} onChange={(source) => patch(selected, { source })} options={COUNTER_SOURCES.map((s) => ({ value: s, label: sourceName(s) }))} />
            </div>
          )}
          {item.type === "stop_number" && (
            <div className="w-56 text-[11px] text-zinc-500">
              <Trans>Shows</Trans>
              <Select<"next" | "prev"> label={t`Shows`} value={item.which ?? "next"} onChange={(which) => patch(selected, { which })} options={[{ value: "next", label: t`Next stop's number` }, { value: "prev", label: t`Previous stop's number` }]} />
            </div>
          )}
          {item.type.startsWith("component:") && (
            <div className="flex-1">
              <AddonSettingsForm
                schema={parts.find((c) => `component:${c.id}` === item.type)?.settings ?? {}}
                values={item.settings}
                onChange={(settings) => patch(selected, { settings })}
              />
            </div>
          )}
          {!plain && <div className="w-44 text-[11px] text-zinc-500">
            <Trans>Shows for</Trans>
            <Select<StopKind | "all"> label={t`Shows for`} value={kindChoice(item.kinds)} onChange={(k) => patch(selected, { kinds: kindsOf(k) })} options={kindOptions()} />
          </div>}
          <span className="flex-1" />
          <button type="button" className={addButton} onClick={() => { setItems((all) => all.filter((_, i) => i !== selected)); setSelected(null); }}>
            <Trash2 className="size-3.5" /><Trans>Delete</Trans>
          </button>
        </div>
      )}
      </div>
      </div>
      <div className="w-60 shrink-0 h-[420px] max-h-[55vh] overflow-y-auto custom-scrollbar pr-1">
        {item && selected !== null
          ? <ItemStyleControls key={selected} type={item.type} style={item.style} onChange={(style) => patch(selected, { style })} />
          : <p className="text-[12px] text-zinc-500"><Trans>Select an item to change its look</Trans></p>}
      </div>
      </div>
    </Dialog>
  );
}
