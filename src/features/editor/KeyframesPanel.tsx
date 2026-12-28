// Takes the media panel's place while something that can have keyframes is selected.
import { useMemo } from "react";
import { t } from "@lingui/core/macro";
import { ChevronLeft, ChevronRight, Diamond, X } from "../../components/ui/icons";
import { IntInput } from "../../components/ui/CaptionStyleFields";
import { focusRing, mutedText, panel, raisedPill } from "../../components/ui/frame";
import { Segmented } from "../../components/ui/Segmented";
import { Tip } from "../../components/ui/Tip";
import { cardLabel } from "./cards";
import { type Curve, CurveEditor } from "./CurveEditor";
import { type Ease, keyAt, type Keys, type Prop, SAME, withKey, withoutKey } from "./keyframes";
import { loudest } from "./KeyMarks";
import { type Keyed, keyedOf, type KeyedPatch, patchKeyed, settled, setValue, within } from "./keyed";
import { type Overlay, type Sound, type TextClip, type TimelineData } from "./model";
import { formatTime, player, usePlayerTime } from "./player";
import type { Selection } from "./TimelinePane";

const nameOf = (k: Keyed) => {
  if (k.type === "text") return (k.item as TextClip).title.text;
  if (k.type === "sound") return (k.item as Sound).label;
  const o = k.item as Overlay;
  return o.card ? cardLabel(o.card.name) : (o.items?.[0] as { text?: string } | undefined)?.text || o.path.split("/").pop();
};

const SMOOTH: Curve = [0.333, 0, 0.667, 1];
const STEADY: Curve = [0.333, 0.333, 0.667, 0.667];
type Speed = "smooth" | "steady" | "jump" | "custom";
const speedOf = (ease?: Ease): Speed => (Array.isArray(ease) ? "custom" : (ease ?? "smooth"));

interface KeyframesPanelProps {
  timeline: TimelineData;
  selection: Selection;
  commit: (t: TimelineData) => void;
  onCardEdit: (id: string, patch: Partial<Overlay>) => void;
  onClose: () => void;
}

export function KeyframesPanel({ timeline, selection, commit, onCardEdit, onClose }: KeyframesPanelProps) {
  const time = usePlayerTime();
  const k = useMemo(() => keyedOf(timeline, selection), [timeline, selection]);
  if (!k) return null;

  const save = (patch: KeyedPatch) => ((k.item as Overlay).card ? onCardEdit(k.id, patch) : commit(patchKeyed(timeline, k, patch)));
  const local = k.local(within(k, time));
  const lists = k.props.flatMap((prop) => (k.keys[prop]?.length ? [[prop, k.keys[prop]!] as const] : []));
  // Those between two keyframes now, with the one they come from.
  const going = lists.flatMap(([prop, list]) => {
    const i = list.filter((x) => x.t < local + SAME / 2).length - 1;
    return i >= 0 && i < list.length - 1 ? [[prop, list[i]] as const] : [];
  });
  const setEase = (ease: Ease | undefined) =>
    save({
      keys: {
        ...k.keys,
        ...Object.fromEntries(going.map(([prop, from]) => [prop, k.keys[prop]!.map(({ ease: was, ...x }) => ({ ...x, ...(x.t === from.t ? ease && { ease } : was && { ease: was }) }))])),
      },
    });
  /** Without those keyframes; what they show now stays. */
  const without = (props: Prop[]) => {
    const keys: Keys = { ...k.keys };
    props.forEach((prop) => delete keys[prop]);
    save({ ...settled(k, Object.fromEntries(props.map((prop) => [prop, k.value(prop, within(k, time))]))), keys: Object.keys(keys).length ? keys : undefined });
  };
  const toggle = (prop: Prop) => {
    const list = k.keys[prop];
    if (!keyAt(list, local)) return save({ keys: { ...k.keys, [prop]: withKey(list, local, k.stored(prop, k.value(prop, within(k, time)))) } });
    if (list!.length === 1) return without([prop]);
    save({ keys: { ...k.keys, [prop]: withoutKey(list, local) } });
  };

  const ROWS: Record<Prop, { name: string; unit: string; times: number; min: number; max: number }> = {
    position: { name: t`Position`, unit: "", times: 1, min: -1920, max: 3840 },
    size: { name: t`Size`, unit: "%", times: 100, min: 1, max: 1000 },
    rotation: { name: t`Rotation`, unit: "°", times: 1, min: -3600, max: 3600 },
    opacity: { name: t`Opacity`, unit: "%", times: 100, min: 0, max: 100 },
    volume: { name: t`Volume`, unit: "%", times: 100, min: 0, max: k.type === "sound" ? loudest(k.item as Sound) * 100 : 100 },
  };
  const step = `relative flex h-11 w-7 shrink-0 items-center justify-center rounded-lg hover:bg-zinc-500/15 disabled:opacity-30 ${focusRing}`;
  const ease = going[0]?.[1].ease;

  return (
    <aside aria-label={t`Keyframes`} className={`${panel} w-80 shrink-0 overflow-y-auto custom-scrollbar`} data-saves-typing>
      <div className="flex shrink-0 items-center gap-2">
        <h2 className="flex-1 text-[15px] font-bold">{t`Keyframes`}</h2>
        <button type="button" aria-label={t`Close`} onClick={onClose} className={`${raisedPill} relative size-8`}>
          <X className="size-4" />
          <Tip label={t`Close`} align="end" />
        </button>
      </div>
      <div className="flex shrink-0 gap-2 text-[13px]">
        <span className="min-w-0 flex-1 truncate font-semibold">{nameOf(k)}</span>
        <span className={`tabular-nums ${mutedText}`}>{formatTime(time)}</span>
      </div>
      <div className="flex shrink-0 flex-col gap-2">
        {k.props.map((prop) => {
          const { name, unit, times, min, max } = ROWS[prop];
          const list = k.keys[prop] ?? [];
          const here = keyAt(list, local);
          const before = [...list].reverse().find((x) => x.t < local - SAME && k.global(x.t) !== undefined);
          const after = list.find((x) => x.t > local + SAME && k.global(x.t) !== undefined);
          const value = k.value(prop, within(k, time));
          const go = (to: typeof before) => player.set({ time: k.global(to!.t)! });
          return (
            <div key={prop} role="group" aria-label={name} className="flex items-center rounded-xl bg-raised py-2 pl-3 pr-1 text-[13px]">
              <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                <span className="font-semibold">{name}</span>
                <div className="flex items-center gap-2 pr-2">
                  {value.map((v, i) => (
                    <label key={i} className={`flex min-w-0 items-center gap-1 ${value.length > 1 ? "flex-1" : "w-24"} ${mutedText}`}>
                      {value.length > 1 && <span aria-hidden>{"XY"[i]}</span>}
                      <IntInput
                        label={value.length > 1 ? `${name} ${"XY"[i]}` : name}
                        value={v * times}
                        min={min}
                        max={max}
                        onCommit={(next) => save(setValue(k, prop, value.map((old, j) => (j === i ? next / times : old)), time))}
                      />
                      {unit && <span aria-hidden>{unit}</span>}
                    </label>
                  ))}
                </div>
              </div>
              <button type="button" aria-label={t`Previous keyframe`} disabled={!before} onClick={() => go(before)} className={step}>
                <ChevronLeft className="size-4" />
                <Tip label={t`Previous keyframe`} />
              </button>
              <button type="button" aria-label={here ? t`Remove this keyframe` : t`Add a keyframe`} onClick={() => toggle(prop)} className={`${step} ${list.length ? "text-navi" : ""}`}>
                <Diamond className="size-4" fill={here ? "currentColor" : "none"} />
                <Tip label={here ? t`Remove this keyframe` : t`Add a keyframe`} align="end" />
              </button>
              <button type="button" aria-label={t`Next keyframe`} disabled={!after} onClick={() => go(after)} className={step}>
                <ChevronRight className="size-4" />
                <Tip label={t`Next keyframe`} align="end" />
              </button>
            </div>
          );
        })}
      </div>
      {!lists.length && <p className={`text-[13px] leading-5 ${mutedText}`}>{t`Press a diamond to set the first keyframe. Then go to another time and change the value.`}</p>}
      {going.length > 0 && (
        <div className="flex shrink-0 flex-col gap-2">
          <span className="text-[13px] font-semibold">{t`To the next keyframe`}</span>
          <Segmented<Speed>
            compact
            label={t`To the next keyframe`}
            value={speedOf(ease)}
            onChange={(v) => setEase(v === "custom" ? (ease === "steady" ? STEADY : SMOOTH) : v === "smooth" ? undefined : v)}
            options={[{ id: "smooth", label: t`Smooth` }, { id: "steady", label: t`Steady` }, { id: "jump", label: t`Jump` }, { id: "custom", label: t`Custom` }]}
          />
          {Array.isArray(ease) && <CurveEditor curve={ease} onChange={setEase} />}
        </div>
      )}
      <div className="flex-1" />
      {lists.length > 0 && (
        <button type="button" onClick={() => without(lists.map(([prop]) => prop))} className={`${raisedPill} h-10 text-[13px]`}>
          {t`Remove all keyframes`}
        </button>
      )}
    </aside>
  );
}
