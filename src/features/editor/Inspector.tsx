import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import {
  ArrowDown,
  ArrowUp,
  Copy,
  Download,
  Eye,
  EyeOff,
  Music,
  Trash2,
  VolumeX,
} from "../../components/ui/icons";
import { Segmented } from "../../components/ui/Segmented";
import { Slider } from "../../components/ui/Slider";
import { StepButtons } from "../../components/ui/StepButtons";
import { Switch } from "../../components/ui/Switch";
import { CaptionRow, CaptionStyleFields, IntInput } from "../../components/ui/CaptionStyleFields";
import { useWorkspace } from "../../hooks/useWorkspace";
import type { TextStyle } from "../../types";
import { videoStops } from "../../utils/courses";
import { formatTimeValue, parseTime } from "../../utils/timeInput";
import { resolveCaptionStyle } from "../../utils/textStyle";
import {
  clipLength,
  isMade,
  voiceKey,
  isSong,
  isVoice,
  layout,
  listed,
  MIN_CUE,
  MIN_SEGMENT,
  PlacedCue,
  placedCues,
  placedTexts,
  type Overlay,
  overlayStartAt,
  placeCue,
  placedSounds,
  type PlacedSound,
  speakingAt,
  voiceOf,
  placedOverlays,
  type PlacedOverlay,
  type PlacedSegment,
  Segment,
  clampSpeed,
  speedOf,
  SubtitleCue,
  TimelineData,
} from "./model";
import { duplicateSound, editClip, linkSound, moveSound, patchSound, partsOf, playFrom, removeSentence, removeSound, sentencesOn, setWholeVideo, setCuesLinked, trimSound, unlinkSound } from "./audio";
import { formatTime, player, usePlayerTime } from "./player";
import { patchOverlay, removeOverlay, reorderOverlay } from "./overlays";
import { keyedOf, setValue, volumeAt, within } from "./keyed";
import { scaleCards } from "./cards";
import { useUI } from "../../hooks/useUI";
import { type CardLook, type CardLookName, type Corners, lookOf, saveMyLook } from "./cardLook";
import { Checkbox } from "../../components/ui/Checkbox";
import { ColorSwatches, hexToRgb, rgbToHex } from "../../components/ui/ColorSwatches";
import { LineColorField } from "../map/components/LegColorButton";
import { walkLegOf } from "../../services/stopRegen";
import { CardScopeSwitch } from "./CardScopeSwitch";
import { BannerItemsEditor } from "../page/BannerItemsEditor";
import { ARTBOARD, hudWithCardBox, type Item } from "../page/pageModel";
import { selectedCueIds, type Selection } from "./TimelinePane";
import { VoiceSentences, type VoiceRedo } from "./VoiceSentences";
import { PhotoBoardPanel } from "./PhotoBoardPanel";
import { TransitionFields, transitionName } from "./TransitionFields";
import { Group, GroupList } from "./Groups";
import { TitlePanel } from "./TitlePanel";
import { SoundLevels } from "./SoundLevels";

const percent = (v: number) => `${Math.round(v * 100)}%`;

interface InspectorProps {
  timeline: TimelineData;
  selection: Selection;
  onSelect: (s: Selection) => void;
  total: number;
  commit: (t: TimelineData) => void;
  onDuplicate: (id: string) => void;
  onRemoveSegment: (id: string) => void;
  onRemoveCues: (ids: string[]) => void;
  onSaveSrt: () => void;
  onRedrawOverlay: (id: string, items: Item[]) => void;
  onCardEdit: (id: string, patch: Partial<Overlay>) => void;
  voiceRedo?: (path: string) => VoiceRedo;
}

const input =
  "h-8 w-full px-2 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[12px] text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi focus:ring-2 focus:ring-navi/20 transition tabular-nums";

export const SPEED_FIELD = "clip-speed";
export const iconButton =
  "flex items-center justify-center gap-1.5 h-8 px-2.5 rounded-lg text-[12px] font-medium text-zinc-700 dark:text-zinc-200 hover:bg-raised transition-colors";

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="px-4 py-3 border-b border-zinc-100 dark:border-white/5">
      <h4 className="mb-2 text-[11px] font-medium text-zinc-400 dark:text-zinc-500">{title}</h4>
      <div className="space-y-2.5">{children}</div>
    </section>
  );
}

export function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-[12px] text-zinc-600 dark:text-zinc-300 shrink-0">{label}</span>
      <div className="w-28 [&>[role=switch]]:block [&>[role=switch]]:ml-auto">{children}</div>
    </div>
  );
}

// "Start" and "End" here are moments on the timeline; the same words elsewhere mean a route's start (the Japanese differs).
export const startLabel = () => t({ message: "Start", context: "a moment on the timeline" });
export const endLabel = () => t({ message: "End", context: "a moment on the timeline" });
const unitLabel = (unit: "sec" | "min") =>
  unit === "min" ? t({ message: "min", context: "unit of time" }) : t({ message: "sec", context: "unit of time" });

/** From when to when, for a closed Timing group. */
export const span = (from: number, to: number) => `${formatTime(from)} – ${formatTime(to)}`;

// A time in seconds, written the way people read it: `12.50 sec` under a minute, `1:06.00 min` from a minute on. Typing
// "75", "1:15", "1m15s" or "1.5m" all work; the unit shown in the box says which one you are looking at.
export function TimeField({ label, value, onCommit, min, max, step = 0.1 }: { label?: string; value: number; onCommit: (v: number) => void; min?: number; max?: number; step?: number }) {
  const shown = formatTimeValue(value);
  const [text, setText] = useState(shown.text);
  useEffect(() => setText(formatTimeValue(value).text), [value]);
  const clampTime = (v: number) => +Math.min(max ?? Infinity, Math.max(min ?? -Infinity, v)).toFixed(2);
  const done = () => {
    const parsed = parseTime(text);
    if (parsed === null) return setText(shown.text);
    const clamped = clampTime(parsed);
    setText(formatTimeValue(clamped).text);
    if (Math.abs(clamped - value) > 0.001) onCommit(clamped);
  };
  const stepBy = (dir: 1 | -1) => {
    const next = clampTime((parseTime(text) ?? value) + dir * step);
    setText(formatTimeValue(next).text);
    if (Math.abs(next - value) > 0.001) onCommit(next);
  };
  return (
    <div className="relative">
      <input
        type="text"
        inputMode="decimal"
        aria-label={label}
        value={text}
        title={t`Type seconds, or a time like 1:15 or 1m15s`}
        onChange={(e) => setText(e.target.value)}
        onBlur={done}
        onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
        className={`${input} pr-[3.25rem] text-right`}
      />
      <span className="pointer-events-none absolute right-6 top-0 h-8 flex items-center text-[11px] text-zinc-400">{unitLabel(shown.unit)}</span>
      <StepButtons onStep={stepBy} />
    </div>
  );
}

function TextBlock({ value, onCommit }: { value: string; onCommit: (v: string) => void }) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <textarea
      value={text}
      rows={3}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => text !== value && onCommit(text)}
      className="w-full px-2 py-1.5 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[13px] leading-snug text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi focus:ring-2 focus:ring-navi/20 transition resize-none"
    />
  );
}

/** Every subtitle, with the one under the playhead highlighted and kept in view. */
function CueList({ cues, onPick }: { cues: PlacedCue[]; onPick: (id: string) => void }) {
  const time = usePlayerTime();
  const listRef = useRef<HTMLUListElement>(null);
  const current = cues.find((c) => time >= c.globalStart && time < c.globalEnd)?.id;

  useEffect(() => {
    const list = listRef.current;
    const row = current ? list?.querySelector<HTMLElement>(`[data-cue="${current}"]`) : null;
    if (!list || !row) return;
    // Scrolls only the list, never the panel around it.
    if (row.offsetTop < list.scrollTop) list.scrollTop = row.offsetTop;
    else if (row.offsetTop + row.offsetHeight > list.scrollTop + list.clientHeight)
      list.scrollTop = row.offsetTop + row.offsetHeight - list.clientHeight;
  }, [current]);

  return (
    <ul ref={listRef} className="relative max-h-64 overflow-y-auto custom-scrollbar -mx-2">
      {cues.map((c) => {
        const on = c.id === current;
        return (
          <li key={c.id} data-cue={c.id}>
            <button
              type="button"
              onClick={() => {
                onPick(c.id);
                player.set({ playing: false, time: c.globalStart });
              }}
              aria-current={on || undefined}
              className={`w-full flex gap-2 px-2 py-1.5 rounded-md text-left transition-colors ${
                on ? "bg-navi/10" : "hover:bg-raised"
              }`}
            >
              <span className={`shrink-0 w-11 text-[11px] tabular-nums pt-px ${on ? "text-navi" : "text-zinc-400"}`}>
                {formatTime(c.globalStart, false)}
              </span>
              <span className={`text-[12px] leading-snug line-clamp-2 ${on ? "text-zinc-900 dark:text-white" : "text-zinc-700 dark:text-zinc-300"}`}>
                {c.text}
              </span>
            </button>
          </li>
        );
      })}
      {!cues.length && <li className="px-2 text-[12px] text-zinc-400">{t`No subtitles yet. Use Subtitles in the toolbar.`}</li>}
    </ul>
  );
}

// The panel is narrow, so a style control gets the full width under its label (a switch stays beside it).
export const styleRow: CaptionRow = (key, label, control, hint) =>
  key === "box" ? (
    <div key={key} className="flex items-center justify-between gap-3">
      <span className="text-[12px] text-zinc-600 dark:text-zinc-300">{label}</span>
      {control}
    </div>
  ) : (
    <div key={key}>
      <span className="mb-1 block text-[12px] text-zinc-600 dark:text-zinc-300">{label}</span>
      {control}
      {hint && <p className="mt-1 text-[11px] text-zinc-400">{hint}</p>}
    </div>
  );

/** One subtitle's own style: overrides on top of the default, or pushed to every subtitle. */
function CueStyleSection({ cue, timeline, commit }: { cue: SubtitleCue; timeline: TimelineData; commit: (t: TimelineData) => void }) {
  const { settings, updateSettings, setIsDirty } = useWorkspace();
  const style = resolveCaptionStyle(settings, cue.style);
  const setOwn = (own: TextStyle | undefined) =>
    commit({ ...timeline, subtitles: timeline.subtitles.map((c) => (c.id === cue.id ? { ...c, style: own } : c)) });
  const othersStyled = timeline.subtitles.some((c) => c.id !== cue.id && c.style);
  const applyToAll = () => {
    if (othersStyled && !window.confirm(t`Other subtitles have their own style. Replace it with this one?`)) return;
    updateSettings({ caption_style: { ...style } });
    setIsDirty(true);
    commit({ ...timeline, subtitles: timeline.subtitles.map(({ style: _own, ...c }) => c) });
  };
  return (
    <Section title={t`Style`}>
      <p className="text-[11px] text-zinc-400">
        {cue.style ? t`This subtitle has its own style.` : t`Uses the default subtitle style. Changes here apply to this subtitle only.`}
      </p>
      <CaptionStyleFields style={style} onChange={(patch) => setOwn({ ...(cue.style ?? {}), ...patch })} row={styleRow} />
      <div className="flex flex-wrap items-center gap-1 -mx-1">
        <button type="button" className={iconButton} onClick={applyToAll}>
          <Trans>Apply to all subtitles</Trans>
        </button>
        {cue.style && (
          <button type="button" className={iconButton} onClick={() => setOwn(undefined)}>
            <Trans>Use default style</Trans>
          </button>
        )}
      </div>
    </Section>
  );
}

/** Several subtitles at once: a style change is written into each one's own style. Shows the first one's values. */
function MultiCueSection({ ids, timeline, commit, onRemove }: { ids: string[]; timeline: TimelineData; commit: (t: TimelineData) => void; onRemove: (ids: string[]) => void }) {
  const { settings } = useWorkspace();
  const first = timeline.subtitles.find((c) => ids.includes(c.id));
  const style = resolveCaptionStyle(settings, first?.style);
  const patchAll = (fn: (c: SubtitleCue) => SubtitleCue) =>
    commit({ ...timeline, subtitles: timeline.subtitles.map((c) => (ids.includes(c.id) ? fn(c) : c)) });
  return (
    <div className="overflow-y-auto custom-scrollbar">
      <Section title={t`${ids.length} subtitles selected`}>
        <p className="text-[11px] text-zinc-400">
          <Trans>Drag them on the timeline to move them together. Style changes apply to every selected subtitle.</Trans>
        </p>
      </Section>
      <Section title={t`Style`}>
        <CaptionStyleFields style={style} onChange={(patch) => patchAll((c) => ({ ...c, style: { ...(c.style ?? {}), ...patch } }))} row={styleRow} />
        <div className="flex flex-wrap items-center gap-1 -mx-1">
          <button type="button" className={iconButton} onClick={() => patchAll(({ style: _own, ...c }) => c)}>
            <Trans>Use default style</Trans>
          </button>
        </div>
      </Section>
      <div className="px-3 py-3">
        <button type="button" className={`${iconButton} text-red-500 dark:text-red-400`} onClick={() => onRemove(ids)}>
          <Trash2 className="w-3.5 h-3.5" /> <Trans>Delete {ids.length} subtitles</Trans>
        </button>
      </div>
    </div>
  );
}

const TEXT_SIZES = () => [
  { id: "1", label: t`Normal` },
  { id: "1.25", label: t`Large` },
  { id: "1.5", label: t`Extra large` },
];

const LOOK_TEXT: Record<CardLookName, string> = { solid: "#1A1A1A", glass: "#FFFFFF", minimal: "#FFFFFF", bold: "#1A1A1A" };

/** The whole-video card look (`hud.cards`); it ignores "Apply to". `next` shows the Next stop lines when the selected card is that card. */
export function CardLookGroup({ next }: { next: boolean }) {
  const { settings, updateSettings, setIsDirty } = useWorkspace();
  const { showToast } = useUI();
  const hud = settings.hud!;
  const look = lookOf(hud);
  const write = (cards: CardLook) => {
    updateSettings({ hud: { ...hud, cards } });
    setIsDirty(true);
  };
  const lines = look.next ?? {};
  const pickColor = (key: "card" | "text", fallback: string) => (
    <ColorSwatches color={hexToRgb(look[key] ?? fallback)} onChange={(c) => write({ ...look, [key]: rgbToHex(c) })} />
  );
  const field = (label: string, children: ReactNode) => (
    <div className="space-y-1.5">
      <div className="text-[12px] text-zinc-500 dark:text-zinc-400">{label}</div>
      {children}
    </div>
  );
  const lineOptions = [
    ["heading", t`The line above ("Next stop")`],
    ["previous", t`Where you came from`],
    ["number", t`Stop number`],
  ] as const;
  return (
    <>
      {field(
        t`Card look`,
        <Segmented<CardLookName>
          compact
          className="w-full"
          value={look.look}
          onChange={(v) => write({ ...look, look: v })}
          options={[
            { id: "solid", label: t`Solid` },
            { id: "glass", label: t`Glass` },
            { id: "minimal", label: t`Minimal` },
            { id: "bold", label: t({ message: "Bold", context: "card look" }) },
          ]}
        />,
      )}
      {field(
        t`Card color`,
        <fieldset disabled={look.look === "minimal" || look.look === "bold"} className="m-0 min-w-0 border-0 p-0 disabled:opacity-40">
          {pickColor("card", look.look === "glass" ? "#2A2E37" : "#FFFFFF")}
        </fieldset>,
      )}
      {field(
        t`Text color`,
        <fieldset disabled={look.look === "bold"} className="m-0 min-w-0 border-0 p-0 disabled:opacity-40">
          {pickColor("text", LOOK_TEXT[look.look])}
        </fieldset>,
      )}
      {field(
        t({ message: "Corners", context: "card look" }),
        <Segmented<Corners>
          compact
          className="w-full"
          value={look.corners ?? "rounded"}
          onChange={(v) => write({ ...look, corners: v })}
          options={[
            { id: "square", label: t`Square` },
            { id: "rounded", label: t`Rounded` },
            { id: "pill", label: t`Pill` },
          ]}
        />,
      )}
      {next &&
        field(
          t`Next stop card shows`,
          <div className="space-y-1.5">
            {lineOptions.map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-[12px] text-zinc-600 dark:text-zinc-300">
                <Checkbox label={label} checked={lines[key] !== false} onChange={(on) => write({ ...look, next: { ...lines, [key]: on } })} />
                {label}
              </label>
            ))}
          </div>,
        )}
      <button type="button" className={iconButton} onClick={() => saveMyLook(look).then(() => showToast(t`Saved`, "success"), () => showToast(t`Failed to save settings`, "error"))}>
        <Trans>Save as my look</Trans>
      </button>
      <button
        type="button"
        className={iconButton}
        onClick={() => {
          const { card: _c, text: _t, ...rest } = look;
          write(rest);
        }}
      >
        <Trans>Reset to the look</Trans>
      </button>
      <p className="text-[11px] text-zinc-400">{t`Subtitles move above cards on their own.`}</p>
    </>
  );
}

/** A leg card: hide it, and the text size of every card (one setting, `hud.text_scale`; the pictures follow at once and are redrawn sharper at the next render). */
function CardGroup({ overlay, p }: { overlay: PlacedOverlay; p: InspectorProps }) {
  const { settings, updateSettings, setIsDirty } = useWorkspace();
  const scale = Number(settings.hud?.text_scale) || 1;
  return (
    <Group panel="card" id="card" title={t`Card`}>
      <div className="space-y-1.5">
        <div className="text-[12px] text-zinc-500 dark:text-zinc-400">{t`Apply to`}</div>
        <CardScopeSwitch className="w-full" />
      </div>
      {settings.hud && <CardLookGroup next={overlay.card?.name === "next"} />}
      {settings.hud && (
        <div className="space-y-1.5">
          <div className="text-[12px] text-zinc-500 dark:text-zinc-400">{t`Text size`}</div>
          <Segmented<string>
            compact
            className="w-full"
            value={String(scale)}
            options={TEXT_SIZES()}
            onChange={(v) => {
              updateSettings({ hud: { ...settings.hud, text_scale: Number(v) } });
              p.commit(scaleCards(p.timeline, scale, Number(v)));
              setIsDirty(true);
            }}
          />
        </div>
      )}
      <button type="button" className={iconButton} onClick={() => p.onCardEdit(overlay.id, { hidden: !overlay.hidden })}>
        {overlay.hidden ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />} {overlay.hidden ? <Trans>Show</Trans> : <Trans>Hide</Trans>}
      </button>
      {settings.hud && (
        <button
          type="button"
          className={iconButton}
          onClick={() => {
            updateSettings({ hud: hudWithCardBox(settings.hud!, overlay.card!.name, { x: overlay.x, y: overlay.y, width: overlay.width, drawnWidth: overlay.card!.drawn[0], hidden: overlay.hidden }) });
            setIsDirty(true);
          }}
        >
          <Trans>Set as default for new projects</Trans>
        </button>
      )}
    </Group>
  );
}

function OverlaySection({ overlay, placed, p }: { overlay: PlacedOverlay; placed: PlacedSegment[]; p: InspectorProps }) {
  const [designing, setDesigning] = useState(false);
  const patch = (change: Partial<Overlay>) => p.commit(patchOverlay(p.timeline, overlay.id, change));
  const place = (change: Partial<Overlay>) => (overlay.card ? p.onCardEdit(overlay.id, change) : patch(change)); // a card's place goes to this leg or all, as "Apply to" says
  // The place and size it has now, which its keyframes may change.
  const time = usePlayerTime();
  const k = keyedOf(p.timeline, { type: "overlay", id: overlay.id })!;
  const now = within(k, time);
  const [[cx, cy], [size], [opacity]] = [k.value("position", now), k.value("size", now), k.value("opacity", now)];
  const full = overlay.fullWidth ?? overlay.card?.drawn[0] ?? overlay.width;
  const width = Math.round(full * size);
  const [left, top] = [Math.round(cx - width / 2), Math.round(cy - (width * overlay.height) / overlay.width / 2)];
  const reposition = (x: number, y: number) => place(setValue(k, "position", [cx + x - left, cy + y - top], now));
  const { start: home, length: clipLength } = placed.find((x) => x.seg.id === overlay.segmentId)!;
  const items = (overlay.items ?? []) as Item[];
  const words = items.find((i) => i.type === "text" && !i.source);
  const [text, setText] = useState(words?.text ?? "");
  useEffect(() => setText(words?.text ?? ""), [words?.text]);
  const anims = [
    { id: "none", label: t`At once` },
    { id: "fade", label: t`Fade` },
    { id: "slide", label: t`Slide` },
    { id: "pop", label: t`Pop` },
  ];
  const panel = overlay.card ? "card" : "banner";
  const anim = (value: string) => (value === "fade" || value === "slide" || value === "pop" ? value : undefined);
  return (
    <div className="overflow-y-auto custom-scrollbar">
      {words && (
        <Section title={t`Text`}>
          <textarea
            value={text}
            rows={2}
            onChange={(e) => setText(e.target.value.replace(/\n/g, " "))}
            onBlur={() => text !== words.text && p.onRedrawOverlay(overlay.id, items.map((i) => (i === words ? { ...i, text } : i)))}
            onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLTextAreaElement).blur()}
            className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[13px] leading-snug text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi focus:ring-2 focus:ring-navi/20 transition resize-none"
          />
        </Section>
      )}
      {(overlay.kind === "banner" || overlay.kind === "text") && (
        <div className="px-1.5">
          <button type="button" className={iconButton} onClick={() => setDesigning(true)}>
            <Trans>Edit look and layout</Trans>
          </button>
        </div>
      )}
      {home + overlay.end > overlay.globalEnd + 0.01 && (
        <p className="px-4 pt-3 text-[12px] text-zinc-600 dark:text-zinc-400">
          {overlay.videoDuration && overlay.start + overlay.videoDuration - (overlay.trimIn ?? 0) < overlay.end - 0.01 && overlay.globalEnd < home + clipLength - 0.01
            ? t`Hidden where its video runs out.`
            : t`Hidden past the end of its clip.`}
        </p>
      )}
      <GroupList>
        {overlay.card && <CardGroup overlay={overlay} p={p} />}
        <Group panel={panel} id="animation" title={t`Animation`} summary={[...new Set([overlay.animIn, overlay.animOut])].map((v) => anims.find((a) => a.id === (v ?? "none"))!.label).join(" · ")}>
          {styleRow("in", t`Comes in`, <Segmented<string> compact label={t`Comes in`} value={overlay.animIn ?? "none"} onChange={(v) => patch({ animIn: anim(v) })} options={anims} />)}
          {styleRow("out", t`Goes out`, <Segmented<string> compact label={t`Goes out`} value={overlay.animOut ?? "none"} onChange={(v) => patch({ animOut: anim(v) })} options={anims} />)}
        </Group>
        <Group panel={panel} id="position" title={t`Position and size`}>
          <Row label="X">
            <IntInput value={left} min={0} max={1920} onCommit={(v) => reposition(v, top)} />
          </Row>
          <Row label="Y">
            <IntInput value={top} min={0} max={1080} onCommit={(v) => reposition(left, v)} />
          </Row>
          <Row label={t`Width`}>
            <IntInput value={width} min={24} max={1920} onCommit={(v) => place(setValue(k, "size", [v / full], now))} />
          </Row>
          <Row label={t`Opacity`}>
            <Slider label={t`Opacity`} format={percent} value={opacity} min={0.1} max={1} step={0.05} onCommit={(v) => place(setValue(k, "opacity", [v], now))} />
          </Row>
        </Group>
        <Group panel={panel} id="layer" title={t`Layer`}>
          <div className="flex items-center gap-1 -mx-1">
            <button type="button" className={iconButton} onClick={() => p.commit(reorderOverlay(p.timeline, overlay.id, 1))}>
              <ArrowUp className="w-3.5 h-3.5" /> <Trans>Bring forward</Trans>
            </button>
            <button type="button" className={iconButton} onClick={() => p.commit(reorderOverlay(p.timeline, overlay.id, -1))}>
              <ArrowDown className="w-3.5 h-3.5" /> <Trans>Send backward</Trans>
            </button>
          </div>
        </Group>
        <Group panel={panel} id="timing" title={t`Timing`} summary={span(overlay.globalStart, overlay.globalEnd)}>
          <Row label={startLabel()}>
            <TimeField value={overlay.globalStart} min={home} max={overlay.globalEnd - MIN_CUE} onCommit={(v) => patch(overlayStartAt(overlay, v - home))} />
          </Row>
          <Row label={endLabel()}>
            <TimeField value={home + overlay.end} min={overlay.globalStart + MIN_CUE} onCommit={(v) => patch({ end: v - home })} />
          </Row>
          {overlay.kind === "video" && (
            <Row label={t`Play the video from`}>
              <TimeField value={overlay.trimIn ?? 0} min={0} max={Math.max(0, (overlay.videoDuration ?? 0) - MIN_CUE)} onCommit={(v) => patch({ trimIn: v })} />
            </Row>
          )}
        </Group>
      </GroupList>
      <div className="flex items-center gap-1 px-3 py-3">
        <button
          type="button"
          className={`${iconButton} text-red-500 dark:text-red-400`}
          onClick={() => {
            p.commit(removeOverlay(p.timeline, overlay.id));
            p.onSelect(null);
          }}
        >
          <Trash2 className="w-3.5 h-3.5" /> <Trans>Delete</Trans>
        </button>
      </div>
      {designing && (
        <BannerItemsEditor
          plain
          banner={{ id: overlay.id, x: 0, y: 0, w: 360 / ARTBOARD.w, h: 90 / ARTBOARD.h, anim: "none", items }}
          onClose={() => setDesigning(false)}
          onDone={(next) => {
            setDesigning(false);
            p.onRedrawOverlay(overlay.id, next);
          }}
        />
      )}
    </div>
  );
}

function SoundSection({ sound, sentence, placed, p }: { sound: PlacedSound; sentence?: number; placed: PlacedSegment[]; p: InspectorProps }) {
  const { timeline, commit } = p;
  const told = partsOf(timeline, sound.id).some((s) => sentencesOn(s).length);
  const voice = isVoice(sound);
  const own = sound.role === "clip";
  const clip = sound.link && placed.find((x) => x.seg.id === sound.link!.clip);
  const patch = (change: Parameters<typeof patchSound>[2]) => commit(patchSound(timeline, sound.id, change));
  const song = isSong(sound);
  const longest = song ? undefined : Math.max(MIN_CUE, (sound.duration - sound.trimIn) / (sound.speed || 1));
  const copied = duplicateSound(timeline, sound.id);
  return (
    <Section title={voice ? t`Narration` : own ? t`Original sound` : sound.label}>
      {told && <VoiceSentences {...{ sound, sentence, timeline, commit }} onSelect={p.onSelect} redo={p.voiceRedo?.(sound.path) ?? null} />}
      {!song && (
        <Row label={t`Linked to clip`}>
          <Switch checked={!!sound.link} onChange={(on) => commit((on ? linkSound : unlinkSound)(timeline, sound.id))} label={t`Linked to clip`} />
        </Row>
      )}
      {song && timeline.sounds!.filter(isSong).length === 1 && (
        <Row label={t`Whole video`}>
          <Switch checked={!!sound.toEnd && !sound.globalStart} onChange={(on) => commit(setWholeVideo(timeline, sound.id, on))} label={t`Whole video`} />
        </Row>
      )}
      {told ? null : clip ? (
        <Row label={t`Starts after`}>
          <TimeField value={sound.link!.at} min={-clip.start} onCommit={(v) => commit(moveSound(timeline, sound.id, clip.start + v))} />
        </Row>
      ) : (
        <Row label={t`Starts at`}>
          <TimeField value={sound.globalStart} min={0} onCommit={(v) => commit(moveSound(timeline, sound.id, v))} />
        </Row>
      )}
      {!told && (
        <>
          <Row label={t`Length`}>
            <TimeField value={sound.length} min={MIN_CUE} max={longest} onCommit={(v) => commit(trimSound(timeline, sound.id, "end", sound.globalStart + v))} />
          </Row>
          <Row label={t`Play from`}>
            <TimeField value={sound.trimIn} min={0} max={Math.max(0, sound.duration - MIN_CUE)} onCommit={(v) => commit(playFrom(timeline, sound.id, v))} />
          </Row>
        </>
      )}
      <SoundLevels timeline={timeline} id={sound.id} commit={commit} className="text-[12px] text-zinc-600 dark:text-zinc-300" />
      {song && (
        <Row label={t`Lower under voice`}>
          <Switch checked={!!sound.duck} onChange={(duck) => patch({ duck })} label={t`Lower under voice`} />
        </Row>
      )}
      {isMade(sound) && (
        <button type="button" className={iconButton} onClick={() => commit({ ...timeline, sounds: timeline.sounds!.map((s) => (s.role === sound.role && voiceKey(s) !== voiceKey(sound) ? { ...s, volume: volumeAt(sound, player.time), keys: undefined } : s)) })}>
          {voice ? <Trans>Apply this volume to all clips</Trans> : <Trans>Apply this volume to all videos</Trans>}
        </button>
      )}
      <Row label={t`Mute`}>
        <Switch checked={!!sound.muted} onChange={(muted) => patch({ muted })} label={voice ? t`Mute narration` : own ? t`Mute original sound` : t`Mute`} />
      </Row>
      {own && (
        <p className="text-[11px] text-zinc-400">
          <Trans>The sound of your own video, mixed under the narration.</Trans>
        </p>
      )}
      {copied && (
        <button
          type="button"
          className="flex items-center gap-2 text-[12px] text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100 transition-colors"
          onClick={() => {
            commit(copied.timeline);
            p.onSelect({ type: "sound", id: copied.sound.id });
          }}
        >
          <Copy className="w-3.5 h-3.5" />
          {t`Duplicate`}
        </button>
      )}
      <button
        type="button"
        className="flex items-center gap-2 text-[12px] text-zinc-500 hover:text-red-500 transition-colors"
        onClick={() => {
          commit(sentence === undefined ? removeSound(timeline, sound.id) : removeSentence(timeline, sound.id, sentence));
          p.onSelect(null);
        }}
      >
        <Trash2 className="w-3.5 h-3.5" />
        {t`Remove`}
      </button>
    </Section>
  );
}

function WalkColorSection({ seg }: { seg: Segment }) {
  const { waypoints } = useWorkspace();
  const leg = walkLegOf(seg, waypoints);
  const stop = leg ? videoStops(waypoints)[leg - 1] : undefined; // 0: the way to the first stop, which has no color of its own
  return stop ? <Section title={t`Line color`}><LineColorField key={stop.id} wp={stop} /></Section> : null;
}

export function Inspector(p: InspectorProps) {
  const { timeline, selection, commit } = p;
  const { placed } = useMemo(() => layout(timeline), [timeline]);
  const cues = useMemo(() => placedCues(listed(timeline), placed), [timeline, placed]);

  const songs = placedSounds(timeline, placed).filter(isSong).sort((a, b) => a.globalStart - b.globalStart);

  const seg = selection?.type === "segment" ? timeline.segments.find((s) => s.id === selection.id) : undefined;
  const pickedCues = selectedCueIds(selection);
  const cue = selection?.type === "cue" && pickedCues.length === 1 ? cues.find((c) => c.id === selection.id) : undefined;
  const text = selection?.type === "text" ? placedTexts(listed(timeline), placed).find((x) => x.id === selection.id) : undefined;

  const cut = (patch: Partial<Segment>) => seg && commit(editClip(timeline, seg.id, patch));
  const patchSegment = (patch: Partial<Segment>) =>
    seg && commit({ ...timeline, segments: timeline.segments.map((s) => (s.id === seg.id ? { ...s, ...patch } : s)) });

  const patchCue = (patchFn: (c: SubtitleCue) => SubtitleCue) =>
    cue && commit({ ...timeline, subtitles: timeline.subtitles.map((c) => (c.id === cue.id ? patchFn(c) : c)) });

  if (seg) {
    const voice = voiceOf(timeline, seg.id);
    return (
      <div className="overflow-y-auto custom-scrollbar">
        <Section title={t`Clip`}>
          <input
            defaultValue={seg.label}
            key={seg.id}
            onBlur={(e) => e.target.value.trim() && e.target.value !== seg.label && patchSegment({ label: e.target.value.trim() })}
            className={`${input} tabular-nums`}
          />
        </Section>
        <WalkColorSection seg={seg} />
        <GroupList>
          <Group panel="clip" id="trim" title={t`Trim`} summary={`${clipLength(timeline, seg).toFixed(1)} s`}>
            <Row label={startLabel()}>
              <TimeField value={seg.trimIn} min={0} max={seg.trimOut - MIN_SEGMENT} onCommit={(v) => cut({ trimIn: v })} />
            </Row>
            <Row label={endLabel()}>
              <TimeField value={seg.trimOut} min={seg.trimIn + MIN_SEGMENT} max={seg.videoDuration} onCommit={(v) => cut({ trimOut: v })} />
            </Row>
            <button type="button" className={iconButton} disabled={seg.trimIn === 0 && seg.trimOut === seg.videoDuration} onClick={() => cut({ trimIn: 0, trimOut: seg.videoDuration })}>
              <Trans>Reset trim</Trans>
            </button>
          </Group>
          {seg.kind !== "intro" && seg.kind !== "outro" && (
            <Group panel="clip" id="speed" title={t`Speed`} summary={`${speedOf(seg)}×`}>
              <Row label={t`Speed`}>
                <input
                  key={`${seg.id}-${speedOf(seg)}`}
                  id={SPEED_FIELD}
                  type="number"
                  min={0.25}
                  max={4}
                  step={0.05}
                  defaultValue={speedOf(seg)}
                  onBlur={(e) => {
                    const v = clampSpeed(Number(e.target.value));
                    if (Number(e.target.value) > 0 && v !== speedOf(seg)) cut({ speed: v });
                  }}
                  onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
                  className={`${input} tabular-nums`}
                />
              </Row>
              <div className="flex flex-wrap gap-1">
                {[0.25, 0.5, 0.75, 1, 1.5, 2, 4].map((v) => (
                  <button key={v} type="button" className={`${iconButton} ${speedOf(seg) === v ? "ring-1 ring-navi" : ""}`} onClick={() => cut({ speed: v })}>
                    {v}×
                  </button>
                ))}
              </div>
              <p className="text-[11px] text-zinc-500 dark:text-zinc-400">{t`This does not affect audio narration.`}</p>
              {voice && (
                <button
                  type="button"
                  className={iconButton}
                  onClick={() => cut({ speed: clampSpeed((seg.trimOut - seg.trimIn) / Math.max(0.5, voice.link!.at + voice.length + 0.5)) })}
                >
                  <Trans>Fit to narration</Trans>
                </button>
              )}
            </Group>
          )}
          {seg.id !== timeline.segments[timeline.segments.length - 1].id && (
            <Group panel="clip" id="transition" title={t`Transition`} summary={transitionName(seg)}>
              <div className="-mx-2.5">
                <TransitionFields timeline={timeline} id={seg.id} commit={commit} />
              </div>
            </Group>
          )}
        </GroupList>
        {seg.kind === "outro" && (() => {
          const at = placed.find((x) => x.seg.id === seg.id);
          const title = timeline.texts.find((x) => x.kind === "outro");
          return at && <PhotoBoardPanel start={at.start} length={at.length} onTitle={title && (() => p.onSelect({ type: "text", id: title.id }))} />;
        })()}
        <div className="flex items-center gap-1 px-3 py-3">
          <button type="button" className={iconButton} onClick={() => p.onDuplicate(seg.id)}>
            <Copy className="w-3.5 h-3.5" /> <Trans>Duplicate</Trans>
          </button>
          <button type="button" className={`${iconButton} text-red-500 dark:text-red-400`} onClick={() => p.onRemoveSegment(seg.id)}>
            <Trash2 className="w-3.5 h-3.5" /> <Trans>Remove</Trans>
          </button>
        </div>
      </div>
    );
  }

  const overlay = selection?.type === "overlay" ? placedOverlays(listed(timeline), placed, true).find((o) => o.id === selection.id) : undefined;
  if (overlay) return <OverlaySection key={overlay.id} overlay={overlay} placed={placed} p={p} />;
  const picked = selection?.type === "sound" ? partsOf(timeline, selection.id)[0] : undefined;
  const sentence = selection?.type === "sound" ? selection.sentence : undefined;
  const sound = picked && placedSounds(timeline, placed).find((s) => s.id === picked.id);
  if (sound) return <SoundSection sentence={sentence} key={sound.id} sound={sound} placed={placed} p={p} />;

  if (text) return <TitlePanel key={text.id} text={text} timeline={timeline} commit={commit} onSelect={p.onSelect} />;

  if (pickedCues.length > 1) return <MultiCueSection ids={pickedCues} timeline={timeline} commit={commit} onRemove={p.onRemoveCues} />;

  if (cue) {
    const move = (g0: number, g1: number) => patchCue((c) => placeCue(timeline, c, g0, g1, true));
    const speaking = !!cue.voice || !!speakingAt(placedSounds(timeline, placed).filter(isVoice), (cue.globalStart + cue.globalEnd) / 2);
    return (
      <div className="overflow-y-auto custom-scrollbar">
        <Section title={t`Subtitle`}>
          <TextBlock value={cue.text} onCommit={(text) => patchCue((c) => ({ ...c, text }))} />
        </Section>
        <Section title={t`Timing`}>
          <Row label={startLabel()}>
            <TimeField value={cue.globalStart} min={0} max={cue.globalEnd - MIN_CUE} onCommit={(v) => move(v, cue.globalEnd)} />
          </Row>
          <Row label={endLabel()}>
            <TimeField value={cue.globalEnd} min={cue.globalStart + MIN_CUE} onCommit={(v) => move(cue.globalStart, v)} />
          </Row>
        </Section>
        {speaking && (
          <Section title={t`Voice`}>
            <Switch checked={!!cue.voice} onChange={(on) => commit(setCuesLinked(timeline, [cue.id], on))} label={t`Move with the voice`} />
          </Section>
        )}
        <CueStyleSection cue={cue} timeline={timeline} commit={commit} />
        <div className="flex items-center gap-1 px-3 py-3">
          <button
            type="button"
            className={`${iconButton} text-red-500 dark:text-red-400`}
            onClick={() => {
              commit({ ...timeline, subtitles: timeline.subtitles.filter((c) => c.id !== cue.id) });
              p.onSelect(null);
            }}
          >
            <Trash2 className="w-3.5 h-3.5" /> <Trans>Delete</Trans>
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col min-h-0 overflow-y-auto custom-scrollbar">
      <Section title={t`Subtitles`}>
        {cues.length > 0 && (
          <div className="flex items-center gap-1 -mx-1">
            <button type="button" className={iconButton} onClick={p.onSaveSrt}>
              <Download className="w-3.5 h-3.5" /> <Trans>Save .srt</Trans>
            </button>
            <button type="button" className={`${iconButton} text-red-500 dark:text-red-400`} onClick={() => commit({ ...timeline, subtitles: [] })}>
              <Trash2 className="w-3.5 h-3.5" /> <Trans>Clear all</Trans>
            </button>
          </div>
        )}
        <CueList cues={cues} onPick={(id) => p.onSelect({ type: "cue", id })} />
      </Section>
      <Section title={t`Songs`}>
        {songs.map((s) => (
          <button key={s.id} type="button" onClick={() => p.onSelect({ type: "sound", id: s.id })} className="flex items-center gap-2 min-h-8 px-2 -mx-2 rounded-md text-left text-[12px] text-zinc-700 dark:text-zinc-300 hover:bg-tile transition-colors">
            <Music className="w-3.5 h-3.5 shrink-0 text-violet-500" />
            <span className="truncate flex-1">{s.label}</span>
            {s.muted && <VolumeX className="w-3.5 h-3.5 shrink-0 text-zinc-400" />}
            <span className="tabular-nums text-zinc-400">{formatTime(s.globalStart, false)}</span>
          </button>
        ))}
        {!songs.length && <p className="text-[12px] text-zinc-400">{t`No music. Use Music in the toolbar.`}</p>}
      </Section>
    </div>
  );
}
