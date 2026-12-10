import { useEffect, useState } from "react";
import { Rnd } from "react-rnd";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Plus, Trash2 } from "../../components/ui/icons";
import { Dialog, dialogButton, dialogInput } from "../../components/ui/Dialog";
import { Select } from "../../components/ui/Select";
import { AddonSettingsForm } from "../../components/ui/settings/AddonSettingsForm";
import { callSidecar } from "../../services/sidecar";
import { kindChoice, kindOptions, kindsOf, StopKind, ARTBOARD, Banner, COUNTER_SOURCES, ComponentInfo, CounterSource, ITEM_TYPES, Item, ItemType, TEXT_SOURCES, TextSource, newComponentItem, newItem, snapBox } from "./pageModel";
import { ShapeOutline } from "./ShapeOutline";

const CANVAS_W = 560;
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
  }
};
const sample: Record<CounterSource, string> = {
  distance_left: "2.0 km", distance_walked: "0 m", time_left: "30 min", stop_count: "0", elevation: "12 m",
  leg_distance: "1.3 km", leg_time: "27 min", next_stop: "Next stop", prev_stop: "Previous stop",
  time_elapsed: "12 min", progress: "45", heading: "E", heading_degrees: "90", elevation_points: "…",
};
const label = (i: Item, parts: ComponentInfo[]) => (i.type.startsWith("component:") ? parts.find((c) => `component:${c.id}` === i.type)?.label ?? i.type : i.type === "text" ? (i.source ? textSourceName(i.source as TextSource) : i.text || "…") : i.type === "counter" ? sample[(i.source as CounterSource | undefined) ?? "distance_left"] : typeName(i.type));

/** The items inside one banner: text, counters (numbers that roll over the leg), the stop number, the mode icon, the stop's picture. */
export function BannerItemsEditor({ banner, onDone, onClose }: { banner: Banner; onDone: (items: Item[]) => void; onClose: () => void }) {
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
      subtitle={<Trans>Counters roll over the leg; with the page layout on they show where the leg starts.</Trans>}
      width="w-[640px]"
      onClose={onClose}
      footer={
        <>
          <button type="button" className={dialogButton.secondary} onClick={onClose}><Trans>Cancel</Trans></button>
          <button type="button" className={dialogButton.primary} onClick={() => onDone(items)}><Trans>Done</Trans></button>
        </>
      }
    >
      <div className="flex flex-wrap gap-1 mb-3">
        {ITEM_TYPES.map((type) => (
          <button key={type} type="button" className={addButton} onClick={() => { setItems((all) => [...all, newItem(type, bw / bh)]); setSelected(items.length); }}>
            <Plus className="size-3.5" />{typeName(type)}
          </button>
        ))}
        {parts.map((c) => (
          <button key={c.id} type="button" className={addButton} onClick={() => { setItems((all) => [...all, newComponentItem(c)]); setSelected(items.length); }}>
            <Plus className="size-3.5" />{c.label}
          </button>
        ))}
      </div>
      <div className="flex justify-center rounded-lg bg-zinc-100 dark:bg-zinc-950/60 p-3 overflow-auto" onMouseDown={(e) => e.target === e.currentTarget && setSelected(null)}>
        <div className={`relative shrink-0 bg-navi/10 ${banner.shape ? "" : "rounded-lg border-2 border-navi"}`} style={{ width: W, height: H }} data-testid="banner-canvas">
          {items.map((it, at) => (
            <Rnd
              key={at}
              bounds="parent"
              size={{ width: it.w * W, height: it.h * H }}
              position={{ x: it.x * W, y: it.y * H }}
              minWidth={0.02 * W}
              minHeight={0.02 * H}
              onMouseDown={() => setSelected(at)}
              onDragStop={(_e, d) => patch(at, snapBox({ ...it, x: d.x / W, y: d.y / H }, items.filter((_, i) => i !== at)))}
              onResizeStop={(_e, _dir, ref, _delta, pos) => patch(at, snapBox({ x: pos.x / W, y: pos.y / H, w: ref.offsetWidth / W, h: ref.offsetHeight / H }, items.filter((_, i) => i !== at), "resize"))}
              className={`border rounded-md bg-white/70 dark:bg-white/10 border-zinc-400 flex items-center justify-center text-[12px] text-zinc-800 dark:text-zinc-100 overflow-hidden select-none ${selected === at ? "ring-2 ring-navi" : ""}`}
            >
              {label(it, parts)}
            </Rnd>
          ))}
          {banner.shape && <div className="absolute inset-0 z-10 pointer-events-none text-navi"><ShapeOutline shape={banner.shape} w={W} h={H} dimOutside /></div>}
        </div>
      </div>
      {item && selected !== null && (
        <div className="mt-3 flex items-end gap-2">
          {item.type === "text" && (
            <>
              <div className="w-56 text-[11px] text-zinc-500">
                <Trans>Shows</Trans>
                <Select<TextSource | "typed"> label={t`Shows`} value={(item.source as TextSource | undefined) ?? "typed"} onChange={(v) => patch(selected, { source: v === "typed" ? undefined : v })} options={(["typed", ...TEXT_SOURCES] as const).map((x) => ({ value: x, label: textSourceName(x) }))} />
              </div>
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
          <div className="w-44 text-[11px] text-zinc-500">
            <Trans>Shows for</Trans>
            <Select<StopKind | "all"> label={t`Shows for`} value={kindChoice(item.kinds)} onChange={(k) => patch(selected, { kinds: kindsOf(k) })} options={kindOptions()} />
          </div>
          <span className="flex-1" />
          <button type="button" className={addButton} onClick={() => { setItems((all) => all.filter((_, i) => i !== selected)); setSelected(null); }}>
            <Trash2 className="size-3.5" /><Trans>Delete</Trans>
          </button>
        </div>
      )}
    </Dialog>
  );
}
