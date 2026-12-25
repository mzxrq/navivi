import { useEffect, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { AlignCenter, AlignLeft, AlignRight, AlignVerticalJustifyCenter, AlignVerticalJustifyEnd, AlignVerticalJustifyStart, Trash2 } from "../../components/ui/icons";
import { CaptionStyleFields, IntInput } from "../../components/ui/CaptionStyleFields";
import { ColorPicker } from "../../components/ui/ColorPicker";
import { focusRing } from "../../components/ui/frame";
import { Segmented } from "../../components/ui/Segmented";
import { Select } from "../../components/ui/Select";
import { Switch } from "../../components/ui/Switch";
import { useWorkspace } from "../../hooks/useWorkspace";
import { DEFAULT_TEXT_KICKER_STYLE, DEFAULT_TEXT_SUBTITLE_STYLE, DEFAULT_TEXT_TITLE_STYLE, type LineAnimation, lineMotion, itemAnimation, TEXT_DEFAULT_MARGIN } from "../../utils/textStyle";
import { Group, GroupList } from "./Groups";
import { endLabel, iconButton, Row, span, startLabel, styleRow, TimeField } from "./Inspector";
import { anchorCue, DEFAULT_TEXT_BOX, MIN_CUE, type placedTexts, TEXT_LOOK_KEYS, type TextClip, type TextLine, type TimelineData } from "./model";
import type { Selection } from "./TimelinePane";

/** The band behind a text item: on or off, its colour, opacity and height. */
function BoxGroup({ text, timeline, commit }: { text: TextClip; timeline: TimelineData; commit: (t: TimelineData) => void }) {
  const patch = (box: TextClip["box"]) =>
    commit({ ...timeline, texts: timeline.texts.map((x) => (x.id === text.id ? { ...x, box } : x)) });
  const box = text.box;
  return (
    <Group panel="title" id="box" title={t`Box behind`} summary={box ? t`On` : t`Off`}>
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
    </Group>
  );
}

const placeName = ({ position = "middle", align = "center" }: TextClip) =>
  ({
    "top left": t`Top left`,
    "top center": t`Top`,
    "top right": t`Top right`,
    "middle left": t`Left`,
    "middle center": t`Middle`,
    "middle right": t`Right`,
    "bottom left": t`Bottom left`,
    "bottom center": t`Bottom`,
    "bottom right": t`Bottom right`,
  })[`${position} ${align}` as const];

/** Where a text item sits, plus sharing its look with others of its kind. */
function PositionGroup({ text, timeline, commit }: { text: TextClip; timeline: TimelineData; commit: (t: TimelineData) => void }) {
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
    <Group panel="title" id="position" title={t`Position`} summary={placeName(text)}>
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
            { id: "center", label: t`Center`, icon: <AlignCenter className="w-3.5 h-3.5" /> },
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
    </Group>
  );
}

const LINES = ["kicker", "title", "subtitle"] as const;
type Line = (typeof LINES)[number];
const DEFAULTS = { kicker: DEFAULT_TEXT_KICKER_STYLE, title: DEFAULT_TEXT_TITLE_STYLE, subtitle: DEFAULT_TEXT_SUBTITLE_STYLE };

function LineInput({ name, value, picked, onPick, onCommit }: { name: string; value: string; picked: boolean; onPick: () => void; onCommit: (v: string) => void }) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <label className="flex items-center gap-3 text-[12px] font-medium text-zinc-700 dark:text-zinc-200">
      <span className="w-20 shrink-0">{name}</span>
      <input
        type="text"
        aria-label={name}
        value={text}
        placeholder={t`Not shown`}
        onFocus={onPick}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => text !== value && onCommit(text)}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
        className={`h-9 w-full min-w-0 rounded-lg border bg-white px-2.5 text-[13px] text-zinc-900 placeholder:text-zinc-500 transition dark:bg-zinc-950/40 dark:text-zinc-100 dark:placeholder:text-zinc-400 ${focusRing} ${picked ? "border-navi ring-1 ring-navi" : "border-zinc-200 dark:border-white/10"}`}
      />
    </label>
  );
}

/** A title: its three lines, the settings of the picked one, then those of the whole title. */
export function TitlePanel({ text, timeline, commit, onSelect }: { text: ReturnType<typeof placedTexts>[number]; timeline: TimelineData; commit: (t: TimelineData) => void; onSelect: (s: Selection) => void }) {
  const [which, setWhich] = useState<Line>("title");
  const patch = (change: Partial<TextClip>) => commit({ ...timeline, texts: timeline.texts.map((x) => (x.id === text.id ? { ...x, ...change } : x)) });
  const move = (g0: number, g1: number) => {
    const { segmentId, start, end } = anchorCue(timeline, text, g0, g1, true);
    patch({ segmentId, start, end });
  };
  const names: Record<Line, string> = { kicker: t`Location line`, title: t`Title`, subtitle: t({ message: "Subtitle", context: "a title's third line" }) };
  // One that its clip's picture already shows is not drawn again, so a line it never had would not appear.
  const lines = LINES.filter((l) => l !== "kicker" || text.kicker || !text.burned_in);
  const line: TextLine = text[which] ?? { text: "" };
  const setLine = (next: TextLine) => patch({ [which]: next });
  const paired = !!text.title.text.trim() && !!text.subtitle.text.trim();
  const motion = lineMotion(which, line.animation, line.delay, itemAnimation(text), text.globalEnd - text.globalStart, paired);
  const animations: { value: LineAnimation; label: string }[] = [
    { value: "pop", label: t`Pop in` },
    { value: "rise", label: t`Rise` },
    { value: "fade", label: t`Fade` },
    { value: "none", label: t`None` },
  ];
  const style = { ...DEFAULTS[which], ...(line.style ?? {}) };
  return (
    <div className="overflow-y-auto custom-scrollbar">
      <div className="space-y-2.5 px-4 pt-4 pb-1.5">
        {lines.map((l) => (
          <LineInput key={l} name={names[l]} value={text[l]?.text ?? ""} picked={l === which} onPick={() => setWhich(l)} onCommit={(words) => patch({ [l]: { ...text[l], text: words } })} />
        ))}
        <Segmented<Line> compact label={t`Text`} className="mt-4!" value={which} onChange={setWhich} options={lines.map((id) => ({ id, label: names[id] }))} />
      </div>
      <GroupList>
        <Group panel="title" id="look" title={t`Look`} summary={`${t`Size`} ${style.font_size}`}>
          <CaptionStyleFields key={which} kind="text" fallbackFont={DEFAULTS[which].font_family} style={style} onChange={(change) => setLine({ ...line, style: { ...(line.style ?? {}), ...change } })} row={styleRow} />
          <Row label={t`Space above`}>
            <IntInput value={line.margin_top ?? 0} min={-300} max={600} onCommit={(v) => setLine({ ...line, margin_top: v || undefined })} />
          </Row>
        </Group>
        <Group panel="title" id="animation" title={t`Animation`} summary={animations.find((a) => a.value === motion.animation)?.label}>
          <Row label={t`Comes in`}>
            <Select<LineAnimation> label={t`Comes in`} value={motion.animation} onChange={(animation) => setLine({ ...line, animation })} options={animations} />
          </Row>
          <Row label={t`Appears after`}>
            <TimeField value={motion.delay} min={0} max={60} onCommit={(v) => setLine({ ...line, delay: +v.toFixed(2) })} />
          </Row>
          <p className="text-[12px] text-zinc-600 dark:text-zinc-400">{t`Seconds after the title item starts. It leaves the same time before the end.`}</p>
        </Group>
        {(line.style || line.animation || line.delay !== undefined || line.margin_top !== undefined) && (
          <button type="button" className={`${iconButton} mb-1.5 -ml-1`} onClick={() => setLine({ text: line.text })}>
            <Trans>Reset style</Trans>
          </button>
        )}
      </GroupList>
      <GroupList>
        <PositionGroup text={text} timeline={timeline} commit={commit} />
        <BoxGroup text={text} timeline={timeline} commit={commit} />
        <Group panel="title" id="timing" title={t`Timing`} summary={span(text.globalStart, text.globalEnd)}>
          <Row label={startLabel()}>
            <TimeField value={text.globalStart} min={0} max={text.globalEnd - MIN_CUE} onCommit={(v) => move(v, text.globalEnd)} />
          </Row>
          <Row label={endLabel()}>
            <TimeField value={text.globalEnd} min={text.globalStart + MIN_CUE} onCommit={(v) => move(text.globalStart, v)} />
          </Row>
        </Group>
      </GroupList>
      <div className="px-3 py-3">
        <button
          type="button"
          className={`${iconButton} text-red-500 dark:text-red-400`}
          onClick={() => {
            commit({ ...timeline, texts: timeline.texts.filter((x) => x.id !== text.id) });
            onSelect(null);
          }}
        >
          <Trash2 className="w-3.5 h-3.5" /> <Trans>Delete</Trans>
        </button>
      </div>
    </div>
  );
}
