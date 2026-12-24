import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  AlignVerticalJustifyCenter,
  AlignVerticalJustifyEnd,
  AlignVerticalJustifyStart,
  ArrowDown,
  ArrowUp,
  Copy,
  Download,
  Eye,
  EyeOff,
  Music,
  Trash2,
} from "../../components/ui/icons";
import { Segmented } from "../../components/ui/Segmented";
import { Select } from "../../components/ui/Select";
import { Slider } from "../../components/ui/Slider";
import { StepButtons } from "../../components/ui/StepButtons";
import { Switch } from "../../components/ui/Switch";
import { ColorPicker } from "../../components/ui/ColorPicker";
import { CaptionRow, CaptionStyleFields, IntInput } from "../../components/ui/CaptionStyleFields";
import { useWorkspace } from "../../hooks/useWorkspace";
import type { TextStyle } from "../../types";
import { videoStops } from "../../utils/courses";
import { formatTimeValue, parseTime } from "../../utils/timeInput";
import {
  DEFAULT_TEXT_KICKER_STYLE,
  DEFAULT_TEXT_SUBTITLE_STYLE,
  DEFAULT_TEXT_TITLE_STYLE,
  LineAnimation,
  lineMotion,
  itemAnimation,
  resolveCaptionStyle,
  TEXT_DEFAULT_MARGIN,
} from "../../utils/textStyle";
import {
  anchorCue,
  setCuesLinked,
  DEFAULT_EXTRA_VOLUME,
  DEFAULT_TEXT_BOX,
  isUnlinked,
  layout,
  listed,
  linkAudio,
  MIN_CUE,
  MIN_SEGMENT,
  PlacedCue,
  placedCues,
  placedTexts,
  type Overlay,
  overlayStartAt,
  patchSound,
  duplicateSound,
  musicParts,
  patchMusicPart,
  removeMusicPart,
  removeSound,
  type Sound,
  placedOverlays,
  type PlacedOverlay,
  type PlacedSegment,
  Segment,
  clampSpeed,
  speedOf,
  SubtitleCue,
  TEXT_LOOK_KEYS,
  TextClip,
  TextLine,
  TimelineData,
  unlinkAudio,
} from "./model";
import { formatTime, player, usePlayerTime } from "./player";
import { patchOverlay, removeOverlay, reorderOverlay } from "./overlays";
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
import { PhotoBoardPanel } from "./PhotoBoardPanel";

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
}

const input =
  "h-8 w-full px-2 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[12px] text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi focus:ring-2 focus:ring-navi/20 transition tabular-nums";

const iconButton =
  "flex items-center justify-center gap-1.5 h-8 px-2.5 rounded-lg text-[12px] font-medium text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors";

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
      <div className="w-28">{children}</div>
    </div>
  );
}

// "Start" and "End" here are moments on the timeline; the same words elsewhere mean a route's start (the Japanese differs).
const startLabel = () => t({ message: "Start", context: "a moment on the timeline" });
const endLabel = () => t({ message: "End", context: "a moment on the timeline" });
const unitLabel = (unit: "sec" | "min") =>
  unit === "min" ? t({ message: "min", context: "unit of time" }) : t({ message: "sec", context: "unit of time" });

// A time in seconds, written the way people read it: `12.50 sec` under a minute, `1:06.00 min` from a minute on. Typing
// "75", "1:15", "1m15s" or "1.5m" all work; the unit shown in the box says which one you are looking at.
export function TimeField({ value, onCommit, min, max, step = 0.1 }: { value: number; onCommit: (v: number) => void; min?: number; max?: number; step?: number }) {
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
                on ? "bg-navi/10" : "hover:bg-zinc-100 dark:hover:bg-white/5"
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
const styleRow: CaptionRow = (key, label, control, hint) =>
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

/** One line of a text clip (title or subtitle): its words and its own look. */
function TextLineSection({
  title,
  line,
  defaults,
  motion,
  onChange,
}: {
  title: string;
  line: TextLine;
  defaults: Required<TextStyle>;
  motion: { animation: LineAnimation; delay: number };
  onChange: (line: TextLine) => void;
}) {
  const [text, setText] = useState(line.text);
  useEffect(() => setText(line.text), [line.text]);
  return (
    <Section title={title}>
      <div>
        <span className="mb-1 block text-[12px] text-zinc-600 dark:text-zinc-300">{t`Text`}</span>
        <textarea
          value={text}
          rows={2}
          aria-label={title}
          onChange={(e) => setText(e.target.value.replace(/\n/g, " "))}
          onBlur={() => text !== line.text && onChange({ ...line, text })}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLTextAreaElement).blur()}
          placeholder={t`Type the words here`}
          className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[13px] leading-snug text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-400 outline-none focus:border-navi focus:ring-2 focus:ring-navi/20 transition resize-none"
        />
        <p className="mt-1 text-[11px] text-zinc-400">{t`Leave empty to hide this line`}</p>
      </div>
      <Row label={t`Animation`}>
        <Select<LineAnimation>
          label={t`Animation`}
          value={motion.animation}
          onChange={(animation) => onChange({ ...line, animation })}
          options={[
            { value: "pop", label: t`Pop in` },
            { value: "rise", label: t`Rise` },
            { value: "fade", label: t`Fade` },
            { value: "none", label: t`None` },
          ]}
        />
      </Row>
      <Row label={t`Space above`}>
        <div className="w-24">
          <IntInput value={line.margin_top ?? 0} min={-300} max={600} onCommit={(v) => onChange({ ...line, margin_top: v || undefined })} />
        </div>
      </Row>
      <Row label={t`Appears after`}>
        <TimeField value={motion.delay} min={0} max={60} onCommit={(v) => onChange({ ...line, delay: +v.toFixed(2) })} />
      </Row>
      <p className="-mt-1 text-[11px] text-zinc-400">{t`Seconds after the title item starts. It leaves the same time before the end.`}</p>
      <CaptionStyleFields
        kind="text"
        fallbackFont={defaults.font_family}
        style={{ ...defaults, ...(line.style ?? {}) }}
        onChange={(patch) => onChange({ ...line, style: { ...(line.style ?? {}), ...patch } })}
        row={styleRow}
      />
      {(line.style || line.animation || line.delay !== undefined || line.margin_top !== undefined) && (
        <button type="button" className={iconButton} onClick={() => onChange({ text: line.text })}>
          <Trans>Reset style</Trans>
        </button>
      )}
    </Section>
  );
}

/** The band behind a text item: on or off, its colour, opacity and height. */
function TextBoxSection({ text, timeline, commit }: { text: TextClip; timeline: TimelineData; commit: (t: TimelineData) => void }) {
  const patch = (box: TextClip["box"]) =>
    commit({ ...timeline, texts: timeline.texts.map((x) => (x.id === text.id ? { ...x, box } : x)) });
  const box = text.box;
  return (
    <Section title={t`Box behind`}>
      <Row label={t`Show a box`}>
        <Switch checked={!!box} onChange={(on) => patch(on ? DEFAULT_TEXT_BOX : undefined)} label={t`Show a box`} />
      </Row>
      {box && (
        <>
          <Row label={t`Color`}>
            <ColorPicker label={t`Box color`} value={box.color} onChange={(color) => patch({ ...box, color })} />
          </Row>
          <Row label={t`Opacity`}>
            <div className="w-24">
              <IntInput value={Math.round(box.opacity * 100)} min={0} max={100} onCommit={(v) => patch({ ...box, opacity: v / 100 })} />
            </div>
          </Row>
          <Row label={t`Height`}>
            <div className="w-24">
              <IntInput value={box.height} min={20} max={1080} onCommit={(v) => patch({ ...box, height: v })} />
            </div>
          </Row>
          {(text.position === "top" || text.position === "bottom") && (
            <Row label={t`Soft edge`}>
              <div className="w-24">
                <IntInput value={box.fade ?? 56} min={0} max={400} onCommit={(v) => patch({ ...box, fade: v })} />
              </div>
            </Row>
          )}
          <p className="-mt-1 text-[11px] text-zinc-400">{t`Full width, at the edge the text sits on. Heights are pixels on a 1080p frame. The soft edge fades what scrolls under the box.`}</p>
          {typeof box.base === "number" && (
            <p className="-mt-1 text-[11px] text-zinc-400">{t`A taller box pushes the outro's content down by the same amount when you export; a shorter one pulls it up.`}</p>
          )}
        </>
      )}
    </Section>
  );
}

/** Where a text item sits and how it moves, plus sharing that look with others of its kind. */
function TextLookSection({ text, timeline, commit }: { text: TextClip; timeline: TimelineData; commit: (t: TimelineData) => void }) {
  const { updateSettings, setIsDirty } = useWorkspace();
  const patch = (change: Partial<TextClip>) =>
    commit({ ...timeline, texts: timeline.texts.map((x) => (x.id === text.id ? { ...x, ...change } : x)) });
  const sameKind = (x: TextClip) => (x.kind ?? "custom") === (text.kind ?? "custom");
  const peers = timeline.texts.filter((x) => x.id !== text.id && sameKind(x));

  const applyToAll = () => {
    const look: Partial<TextClip> = {};
    for (const k of TEXT_LOOK_KEYS) (look as any)[k] = text[k];
    if (text.kind === "credit") delete look.align;
    commit({
      ...timeline,
      texts: timeline.texts.map((x) =>
        x.id === text.id || !sameKind(x)
          ? x
          : { ...x, ...look, title: { ...text.title, text: x.title.text }, subtitle: { ...text.subtitle, text: x.subtitle.text } },
      ),
    });
    // Place names and photo credits come from the pipeline: keep the look for its next run too.
    if (text.kind === "place" || text.kind === "credit") {
      const saved: Record<string, unknown> = {};
      for (const which of ["title", "subtitle"] as const) {
        saved[`${which}_style`] = text[which].style;
        saved[`${which}_animation`] = text[which].animation;
        saved[`${which}_delay`] = text[which].delay;
        saved[`${which}_margin_top`] = text[which].margin_top;
      }
      for (const k of TEXT_LOOK_KEYS) saved[k] = text[k];
      if (text.kind === "credit") delete saved.align; // each photo keeps its own corner
      updateSettings({ [text.kind === "place" ? "place_label_look" : "photo_credit_look"]: JSON.parse(JSON.stringify(saved)) });
      setIsDirty(true);
    }
  };

  return (
    <Section title={t`Position`}>
      <Row label={t`Place`}>
        <Segmented<NonNullable<TextClip["position"]>>
          compact
          iconOnly
          value={text.position ?? "middle"}
          onChange={(v) => patch({ position: v === "middle" ? undefined : v })}
          options={[
            { id: "top", label: t`Top`, icon: <AlignVerticalJustifyStart className="w-3.5 h-3.5" /> },
            { id: "middle", label: t`Middle`, icon: <AlignVerticalJustifyCenter className="w-3.5 h-3.5" /> },
            { id: "bottom", label: t`Bottom`, icon: <AlignVerticalJustifyEnd className="w-3.5 h-3.5" /> },
          ]}
        />
      </Row>
      {text.position && text.position !== "middle" && (
        <Row label={text.position === "top" ? t`Distance from top` : t`Distance from bottom`}>
          <IntInput value={text.margin_v ?? TEXT_DEFAULT_MARGIN} min={0} max={500} onCommit={(v) => patch({ margin_v: v })} />
        </Row>
      )}
      <Row label={t`Align`}>
        <Segmented<NonNullable<TextClip["align"]>>
          compact
          iconOnly
          value={text.align ?? "center"}
          onChange={(v) => patch({ align: v === "center" ? undefined : v })}
          options={[
            { id: "left", label: t`Left`, icon: <AlignLeft className="w-3.5 h-3.5" /> },
            { id: "center", label: t`Centre`, icon: <AlignCenter className="w-3.5 h-3.5" /> },
            { id: "right", label: t`Right`, icon: <AlignRight className="w-3.5 h-3.5" /> },
          ]}
        />
      </Row>
      {text.align && text.align !== "center" && (
        <Row label={text.align === "left" ? t`Distance from left` : t`Distance from right`}>
          <IntInput value={text.margin_h ?? TEXT_DEFAULT_MARGIN} min={0} max={900} onCommit={(v) => patch({ margin_h: v })} />
        </Row>
      )}
      {(peers.length > 0 || text.kind === "place" || text.kind === "credit") && (
        <>
          <button type="button" className={iconButton} onClick={applyToAll}>
            {text.kind === "place" ? (
              <Trans>Apply to all place names</Trans>
            ) : text.kind === "credit" ? (
              <Trans>Apply to all photo credits</Trans>
            ) : (
              <Trans>Apply to all titles like this</Trans>
            )}
          </button>
          <p className="text-[11px] text-zinc-400">
            {text.kind === "place"
              ? t`Copies position and both lines' animation and style. Place names made later use it too.`
              : text.kind === "credit"
                ? t`Copies size, box and distance from the edges; each keeps its own corner. Credits made later use it too.`
                : t`Copies position and both lines' animation and style; the words stay.`}
          </p>
        </>
      )}
    </Section>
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
function CardSection({ overlay, p }: { overlay: PlacedOverlay; p: InspectorProps }) {
  const { settings, updateSettings, setIsDirty } = useWorkspace();
  const scale = Number(settings.hud?.text_scale) || 1;
  return (
    <Section title={t`Card`}>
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
    </Section>
  );
}

function OverlaySection({ overlay, placed, p }: { overlay: PlacedOverlay; placed: PlacedSegment[]; p: InspectorProps }) {
  const [designing, setDesigning] = useState(false);
  const patch = (change: Partial<Overlay>) => p.commit(patchOverlay(p.timeline, overlay.id, change));
  const place = (change: Partial<Overlay>) => (overlay.card ? p.onCardEdit(overlay.id, change) : patch(change)); // a card's place goes to this leg or all, as "Apply to" says
  const { start: home, length: clipLength } = placed.find((x) => x.seg.id === overlay.segmentId)!;
  const items = (overlay.items ?? []) as Item[];
  const words = items.find((i) => i.type === "text" && !i.source);
  const [text, setText] = useState(words?.text ?? "");
  useEffect(() => setText(words?.text ?? ""), [words?.text]);
  const anims = [
    { id: "none", label: t`At once` },
    { id: "fade", label: t`Fade` },
    { id: "slide", label: t`Slide` },
  ];
  const anim = (value: string) => (value === "fade" || value === "slide" ? value : undefined);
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
      {overlay.card && <CardSection overlay={overlay} p={p} />}
      {(overlay.kind === "banner" || overlay.kind === "text") && (
        <div className="px-1.5">
          <button type="button" className={iconButton} onClick={() => setDesigning(true)}>
            <Trans>Edit look and layout</Trans>
          </button>
        </div>
      )}
      <Section title={t`Timing`}>
        <Row label={startLabel()}>
          <TimeField value={overlay.globalStart} min={home} max={overlay.globalEnd - MIN_CUE} onCommit={(v) => patch(overlayStartAt(overlay, v - home))} />
        </Row>
        <Row label={endLabel()}>
          <TimeField value={home + overlay.end} min={overlay.globalStart + MIN_CUE} onCommit={(v) => patch({ end: v - home })} />
        </Row>
        {home + overlay.end > overlay.globalEnd + 0.01 && (
          <p className="text-[11px] text-zinc-400">
            {overlay.videoDuration && overlay.start + overlay.videoDuration - (overlay.trimIn ?? 0) < overlay.end - 0.01 && overlay.globalEnd < home + clipLength - 0.01
              ? t`Hidden where its video runs out.`
              : t`Hidden past the end of its clip.`}
          </p>
        )}
        {overlay.kind === "video" && (
          <Row label={t`Play the video from`}>
            <TimeField value={overlay.trimIn ?? 0} min={0} max={Math.max(0, (overlay.videoDuration ?? 0) - MIN_CUE)} onCommit={(v) => patch({ trimIn: v })} />
          </Row>
        )}
      </Section>
      <Section title={t`Position and size`}>
        <Row label="X">
          <IntInput value={overlay.x} min={0} max={1920} onCommit={(v) => place({ x: v })} />
        </Row>
        <Row label="Y">
          <IntInput value={overlay.y} min={0} max={1080} onCommit={(v) => place({ y: v })} />
        </Row>
        <Row label={t`Width`}>
          <IntInput value={overlay.width} min={24} max={1920} onCommit={(v) => place({ width: v, height: Math.round((v * overlay.height) / overlay.width) })} />
        </Row>
        <Row label={t`Opacity`}>
          <Slider label={t`Opacity`} format={percent} value={overlay.opacity ?? 1} min={0.1} max={1} step={0.05} onCommit={(v) => patch({ opacity: v })} />
        </Row>
      </Section>
      <Section title={t`Comes in`}>
        <Segmented<string> compact value={overlay.animIn ?? "none"} onChange={(v) => patch({ animIn: anim(v) })} options={anims} />
      </Section>
      <Section title={t`Goes out`}>
        <Segmented<string> compact value={overlay.animOut ?? "none"} onChange={(v) => patch({ animOut: anim(v) })} options={anims} />
      </Section>
      <Section title={t`Layer`}>
        <div className="flex items-center gap-1 -mx-1">
          <button type="button" className={iconButton} onClick={() => p.commit(reorderOverlay(p.timeline, overlay.id, 1))}>
            <ArrowUp className="w-3.5 h-3.5" /> <Trans>Bring forward</Trans>
          </button>
          <button type="button" className={iconButton} onClick={() => p.commit(reorderOverlay(p.timeline, overlay.id, -1))}>
            <ArrowDown className="w-3.5 h-3.5" /> <Trans>Send backward</Trans>
          </button>
        </div>
      </Section>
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

function SoundSection({ sound, p }: { sound: Sound; p: InspectorProps }) {
  const patch = (change: Partial<Sound>) => p.commit(patchSound(p.timeline, sound.id, change));
  const rest = (from: number) => Math.max(MIN_CUE, sound.duration - from);
  return (
    <Section title={sound.label}>
      <Row label={t`Start`}>
        <TimeField value={sound.start} min={0} onCommit={(v) => patch({ start: v })} />
      </Row>
      <Row label={t`Length`}>
        <TimeField value={sound.length} min={MIN_CUE} max={rest(sound.trimIn)} onCommit={(v) => patch({ length: v })} />
      </Row>
      <Row label={t`Play from`}>
        <TimeField value={sound.trimIn} min={0} max={Math.max(0, sound.duration - MIN_CUE)} onCommit={(v) => patch({ trimIn: v, length: Math.min(sound.length, rest(v)) })} />
      </Row>
      <Slider label={t`Volume`} format={percent} value={sound.volume} min={0} max={1} step={0.05} onCommit={(v) => patch({ volume: v })} />
      <button
        type="button"
        className="flex items-center gap-2 text-[12px] text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100 transition-colors"
        onClick={() => {
          const made = duplicateSound(p.timeline, sound.id);
          if (!made) return;
          p.commit(made.timeline);
          p.onSelect({ type: "sound", id: made.sound.id });
        }}
      >
        <Copy className="w-3.5 h-3.5" />
        {t`Duplicate`}
      </button>
      <button
        type="button"
        className="flex items-center gap-2 text-[12px] text-zinc-500 hover:text-red-500 transition-colors"
        onClick={() => {
          p.commit(removeSound(p.timeline, sound.id));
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

  const seg = selection?.type === "segment" ? timeline.segments.find((s) => s.id === selection.id) : undefined;
  const pickedCues = selectedCueIds(selection);
  const cue = selection?.type === "cue" && pickedCues.length === 1 ? cues.find((c) => c.id === selection.id) : undefined;
  const text = selection?.type === "text" ? placedTexts(listed(timeline), placed).find((x) => x.id === selection.id) : undefined;
  const patchText = (patch: Partial<TextClip>) =>
    text && commit({ ...timeline, texts: timeline.texts.map((x) => (x.id === text.id ? { ...x, ...patch } : x)) });

  const patchSegment = (patch: Partial<Segment>) =>
    seg && commit({ ...timeline, segments: timeline.segments.map((s) => (s.id === seg.id ? { ...s, ...patch } : s)) });

  const patchCue = (patchFn: (c: SubtitleCue) => SubtitleCue) =>
    cue && commit({ ...timeline, subtitles: timeline.subtitles.map((c) => (c.id === cue.id ? patchFn(c) : c)) });

  if (seg) {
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
        <Section title={t`Trim`}>
          <Row label={startLabel()}>
            <TimeField value={seg.trimIn} min={0} max={seg.trimOut - MIN_SEGMENT} onCommit={(v) => patchSegment({ trimIn: v })} />
          </Row>
          <Row label={endLabel()}>
            <TimeField value={seg.trimOut} min={seg.trimIn + MIN_SEGMENT} max={seg.videoDuration} onCommit={(v) => patchSegment({ trimOut: v })} />
          </Row>
          <button type="button" className={iconButton} disabled={seg.trimIn === 0 && seg.trimOut === seg.videoDuration} onClick={() => patchSegment({ trimIn: 0, trimOut: seg.videoDuration })}>
            <Trans>Reset trim</Trans>
          </button>
        </Section>
        {seg.kind !== "intro" && seg.kind !== "outro" && (
          <Section title={t`Speed`}>
            <Row label={t`Speed`}>
              <input
                key={`${seg.id}-${speedOf(seg)}`}
                type="number"
                min={0.25}
                max={4}
                step={0.05}
                defaultValue={speedOf(seg)}
                onBlur={(e) => {
                  const v = Number(e.target.value);
                  if (v > 0) patchSegment({ speed: clampSpeed(v) });
                }}
                className={`${input} tabular-nums`}
              />
            </Row>
            <div className="flex flex-wrap gap-1">
              {[0.25, 0.5, 0.75, 1, 1.5, 2, 4].map((v) => (
                <button key={v} type="button" className={`${iconButton} ${speedOf(seg) === v ? "ring-1 ring-navi" : ""}`} onClick={() => patchSegment({ speed: v })}>
                  {v}×
                </button>
              ))}
            </div>
            {seg.audio && !isUnlinked(seg) && (
              <button
                type="button"
                className={iconButton}
                onClick={() => patchSegment({ speed: clampSpeed((seg.trimOut - seg.trimIn) / Math.max(0.5, seg.audioOffset + (seg.audioDuration ?? 0) + 0.5)) })}
              >
                <Trans>Fit to narration</Trans>
              </button>
            )}
          </Section>
        )}
        {seg.kind === "outro" && (() => {
          const at = placed.find((x) => x.seg.id === seg.id);
          const title = timeline.texts.find((x) => x.kind === "outro");
          return at && <PhotoBoardPanel start={at.start} length={at.length} onTitle={title && (() => p.onSelect({ type: "text", id: title.id }))} />;
        })()}
        <WalkColorSection seg={seg} />
        {seg.audio && (
          <Section title={t`Narration`}>
            <Row label={t`Linked to clip`}>
              <Switch
                checked={!isUnlinked(seg)}
                onChange={(on) => commit(on ? linkAudio(timeline, seg.id) : unlinkAudio(timeline, seg.id))}
                label={t`Linked to clip`}
              />
            </Row>
            {isUnlinked(seg) ? (
              <Row label={t`Starts at`}>
                <TimeField value={seg.audioStart!} min={0} onCommit={(v) => patchSegment({ audioStart: v })} />
              </Row>
            ) : (
              <Row label={t`Starts after`}>
                <TimeField value={seg.audioOffset} min={0} max={60} onCommit={(v) => patchSegment({ audioOffset: v })} />
              </Row>
            )}
            <Row label={t`Volume`}>
              <Slider label={t`Volume`} format={percent} value={seg.volume} min={0} max={1.5} step={0.05} onCommit={(v) => patchSegment({ volume: v })} />
            </Row>
            <button
              type="button"
              className={iconButton}
              onClick={() => commit({ ...timeline, segments: timeline.segments.map((s) => (s.audio ? { ...s, volume: seg.volume } : s)) })}
            >
              <Trans>Apply this volume to all clips</Trans>
            </button>
            <Row label={t`Mute`}>
              <Switch checked={seg.muted} onChange={(v) => patchSegment({ muted: v })} label={t`Mute narration`} />
            </Row>
            <button type="button" className={iconButton} onClick={() => patchSegment({ audio: undefined, audioDuration: undefined, audioOffset: 0, audioStart: undefined })}>
              <Trans>Remove narration</Trans>
            </button>
          </Section>
        )}
        {seg.extraAudio && (
          <Section title={t`Original sound`}>
            <Row label={t`Volume`}>
              <Slider label={t`Original sound volume`} format={percent} value={seg.extraVolume ?? DEFAULT_EXTRA_VOLUME} min={0} max={1} step={0.05} onCommit={(v) => patchSegment({ extraVolume: v })} />
            </Row>
            <button
              type="button"
              className={iconButton}
              onClick={() =>
                commit({ ...timeline, segments: timeline.segments.map((s) => (s.extraAudio ? { ...s, extraVolume: seg.extraVolume ?? DEFAULT_EXTRA_VOLUME } : s)) })
              }
            >
              <Trans>Apply this volume to all videos</Trans>
            </button>
            <Row label={t`Mute`}>
              <Switch checked={(seg.extraVolume ?? DEFAULT_EXTRA_VOLUME) === 0} onChange={(on) => patchSegment({ extraVolume: on ? 0 : 1 })} label={t`Mute original sound`} />
            </Row>
            <p className="text-[11px] text-zinc-400">
              <Trans>The sound of your own video, mixed under the narration.</Trans>
            </p>
          </Section>
        )}
        <Section title={t`Transition`}>
          <Row label={t`Fade into next`}>
            <Slider label={t`Fade into next`} format={(v) => `${v.toFixed(1)} ${unitLabel("sec")}`} value={seg.fadeIntoNext} min={0} max={2} step={0.1} onCommit={(v) => patchSegment({ fadeIntoNext: +v.toFixed(1) })} />
          </Row>
          <p className="text-[11px] text-zinc-400">{seg.fadeIntoNext > 0 ? t`${seg.fadeIntoNext.toFixed(1)} s dissolve` : t`Hard cut`}</p>
        </Section>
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
  const sound = selection?.type === "sound" ? timeline.sounds?.find((s) => s.id === selection.id) : undefined;
  if (sound) return <SoundSection key={sound.id} sound={sound} p={p} />;
  const bed = selection?.type === "music" ? timeline.music && musicParts(timeline.music, p.total).find((m) => m.id === selection.id) : undefined;
  if (bed) {
    return (
      <Section title={t`Music`}>
        <Row label={t`Volume`}>
          <Slider label={t`Music volume`} format={percent} value={bed.volume} min={0} max={1} step={0.05} onCommit={(v) => p.commit(patchMusicPart(timeline, bed.id, v, p.total))} />
        </Row>
        <button type="button" onClick={() => { p.commit(removeMusicPart(timeline, bed.id, p.total)); p.onSelect(null); }} className="text-[12px] text-red-500 hover:underline">
          <Trans>Mute this part</Trans>
        </button>
      </Section>
    );
  }

  if (text) {
    const paired = !!text.title.text.trim() && !!text.subtitle.text.trim();
    const move = (g0: number, g1: number) => {
      const next = anchorCue(timeline, text, g0, g1, true);
      patchText({ segmentId: next.segmentId, start: next.start, end: next.end });
    };
    return (
      <div className="overflow-y-auto custom-scrollbar">
        <Section title={t`Timing`}>
          <Row label={startLabel()}>
            <TimeField value={text.globalStart} min={0} max={text.globalEnd - MIN_CUE} onCommit={(v) => move(v, text.globalEnd)} />
          </Row>
          <Row label={endLabel()}>
            <TimeField value={text.globalEnd} min={text.globalStart + MIN_CUE} onCommit={(v) => move(text.globalStart, v)} />
          </Row>
        </Section>
        <TextLookSection text={text} timeline={timeline} commit={commit} />
        <TextBoxSection text={text} timeline={timeline} commit={commit} />
        {(text.kind === "intro" || text.kicker) && (
          <TextLineSection
            title={t`Location line`}
            line={text.kicker ?? { text: "" }}
            defaults={DEFAULT_TEXT_KICKER_STYLE}
            motion={lineMotion("kicker", text.kicker?.animation, text.kicker?.delay, itemAnimation(text), text.globalEnd - text.globalStart, paired)}
            onChange={(kicker) => patchText({ kicker })}
          />
        )}
        <TextLineSection
          title={t`Title`}
          line={text.title}
          defaults={DEFAULT_TEXT_TITLE_STYLE}
          motion={lineMotion("title", text.title.animation, text.title.delay, itemAnimation(text), text.globalEnd - text.globalStart, paired)}
          onChange={(title) => patchText({ title })}
        />
        <TextLineSection
          title={t`Subtitle`}
          line={text.subtitle}
          defaults={DEFAULT_TEXT_SUBTITLE_STYLE}
          motion={lineMotion("subtitle", text.subtitle.animation, text.subtitle.delay, itemAnimation(text), text.globalEnd - text.globalStart, paired)}
          onChange={(subtitle) => patchText({ subtitle })}
        />
        <div className="flex items-center gap-1 px-3 py-3">
          <button
            type="button"
            className={`${iconButton} text-red-500 dark:text-red-400`}
            onClick={() => {
              commit({ ...timeline, texts: timeline.texts.filter((x) => x.id !== text.id) });
              p.onSelect(null);
            }}
          >
            <Trash2 className="w-3.5 h-3.5" /> <Trans>Delete</Trans>
          </button>
        </div>
      </div>
    );
  }

  if (pickedCues.length > 1) return <MultiCueSection ids={pickedCues} timeline={timeline} commit={commit} onRemove={p.onRemoveCues} />;

  if (cue) {
    const move = (g0: number, g1: number) => patchCue((c) => anchorCue(timeline, c, g0, g1, true));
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
        {timeline.segments.some((s) => s.audio) && (
          <Section title={t`Voice`}>
            <Switch checked={!cue.unlinked} onChange={(on) => commit(setCuesLinked(timeline, [cue.id], on))} label={t`Move with the voice`} />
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
      <Section title={t`Music`}>
        {timeline.music ? (
          <>
            <div className="flex items-center gap-2 text-[12px] text-zinc-700 dark:text-zinc-300">
              <Music className="w-3.5 h-3.5 shrink-0 text-violet-500" />
              <span className="truncate flex-1">{timeline.music.label}</span>
              <button type="button" aria-label={t`Remove music`} onClick={() => commit({ ...timeline, music: null })} className="p-1.5 -m-1.5 text-zinc-400 hover:text-red-500 transition-colors">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
            <Row label={t`Volume`}>
              <Slider label={t`Music volume`} format={percent} value={timeline.music.volume} min={0} max={1} step={0.05} onCommit={(v) => commit({ ...timeline, music: { ...timeline.music!, volume: v, ...(timeline.music!.parts ? { parts: timeline.music!.parts.map((x) => ({ ...x, volume: v })) } : {}) } })} />
            </Row>
            <Row label={t`Lower under voice`}>
              <Switch checked={!!timeline.music.duck} onChange={(duck) => commit({ ...timeline, music: { ...timeline.music!, duck } })} label={t`Lower under voice`} />
            </Row>
          </>
        ) : (
          <p className="text-[12px] text-zinc-400">{t`No music. Use Music in the toolbar.`}</p>
        )}
      </Section>
    </div>
  );
}
