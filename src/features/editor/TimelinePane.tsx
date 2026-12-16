import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Info, Loader2, Music, Subtitles, Type, UnlinkIcon, Video, Volume2, VolumeX } from "../../components/ui/icons";
import { type RouteClip, isBusyClip } from "../../services/stopRegen";
import {
  anchorCue,
  anchorSubtitle,
  isUnlinked,
  layout,
  MIN_CUE,
  MIN_SEGMENT,
  moveVoice,
  narrationStart,
  newId,
  placedCues,
  PlacedCue,
  placedTexts,
  PlacedText,
  TextClip,
  Segment,
  SegmentKind,
  snapDelta,
  TimelineData,
} from "./model";
import { formatTime, mediaUrl, player, usePlayerTime, usePlaying } from "./player";

export type Selection = { type: "segment" | "text"; id: string } | { type: "cue"; id: string; ids?: string[] } | null;

export const selectedCueIds = (s: Selection): string[] => (s?.type === "cue" ? (s.ids ?? [s.id]) : []);
export const cueSelection = (ids: string[]): Selection => (ids.length ? { type: "cue", id: ids[0], ids } : null);
export type Lane = "video" | "voice" | "text" | "subtitle" | "music";

interface PaneProps {
  timeline: TimelineData;
  projectDir: string;
  selection: Selection;
  pps: number;
  onZoom: (pps: number) => void;
  onSelect: (s: Selection) => void;
  setDraft: (t: TimelineData | null) => void;
  commit: (t: TimelineData) => void;
  onSegmentMenu: (e: React.MouseEvent, seg: Segment) => void;
  onCueMenu: (e: React.MouseEvent, cue: PlacedCue) => void;
  onTextMenu: (e: React.MouseEvent, text: PlacedText) => void;
  onLaneMenu: (e: React.MouseEvent, time: number, lane: Lane) => void;
  onAddText: (time: number) => void;
  /** The stop being made again ("Make again for this stop"): its clips show a spinner. */
  busyJob?: { index: number | RouteClip; kind: string; leg?: number } | null;
}

const LABEL_W = 36;
const GUTTER = 120;
const LANE = { ruler: 26, video: 68, voice: 26, text: 34, credit: 26, subtitle: 34, music: 26 };
// Lanes plus room for the horizontal scrollbar.
export const TIMELINE_HEIGHT = Object.values(LANE).reduce((a, b) => a + b, 0) + 48;

const kindColor: Record<SegmentKind, string> = {
  intro: "bg-violet-500",
  overview: "bg-sky-500",
  route: "bg-navi",
  attraction: "bg-amber-500",
  outro: "bg-violet-500",
  custom: "bg-zinc-500",
};

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

function rulerStep(pps: number): number {
  const steps = [1, 2, 5, 10, 15, 30, 60, 120, 300];
  return steps.find((s) => s * pps >= 70) ?? 600;
}

function Playhead({ scroller, pps }: { scroller: React.RefObject<HTMLDivElement | null>; pps: number }) {
  const time = usePlayerTime();
  const playing = usePlaying();
  const x = time * pps;
  useEffect(() => {
    const el = scroller.current;
    if (!playing || !el) return;
    const visible = x - el.scrollLeft;
    if (visible > el.clientWidth - 60 || visible < 0) el.scrollLeft = Math.max(0, x - 120);
  }, [x, playing, scroller]);
  return (
    <div className="absolute top-0 bottom-0 z-30 pointer-events-none" style={{ left: LABEL_W + x }}>
      <div className="absolute -top-0 -left-[5px] w-[11px] h-[10px] bg-navi" style={{ clipPath: "polygon(0 0,100% 0,50% 100%)" }} />
      <div className="w-px h-full bg-navi" />
    </div>
  );
}

export function TimelinePane(props: PaneProps) {
  const { timeline, projectDir, selection, pps, onSelect, setDraft, commit } = props;
  const scroller = useRef<HTMLDivElement>(null);
  const lanesRef = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<{ id: string; dx: number; drop: number } | null>(null);
  const [marquee, setMarquee] = useState<{ a: number; b: number } | null>(null);
  const pickedCues = useMemo(() => new Set(selectedCueIds(selection)), [selection]);
  const latest = useRef(timeline);
  latest.current = timeline;

  const { placed, total } = useMemo(() => layout(timeline), [timeline]);
  const cues = useMemo(() => placedCues(timeline, placed), [timeline, placed]);
  const allTexts = useMemo(() => placedTexts(timeline, placed), [timeline, placed]);
  // Photo credits get their own lane under the titles.
  const texts = allTexts.filter((x) => x.kind !== "credit");
  const credits = allTexts.filter((x) => x.kind === "credit");
  const width = Math.max(total * pps + GUTTER, 600);

  const timeAt = (clientX: number) => {
    const rect = lanesRef.current?.getBoundingClientRect();
    return rect ? Math.max(0, (clientX - rect.left - LABEL_W) / pps) : 0;
  };

  const startDrag = (e: React.PointerEvent, onMove: (dt: number, ev: PointerEvent) => void, onEnd: (moved: boolean) => void) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const x0 = e.clientX;
    let moved = false;
    const move = (ev: PointerEvent) => {
      const dx = ev.clientX - x0;
      if (!moved && Math.abs(dx) < 3) return;
      moved = true;
      onMove(dx / pps, ev);
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      onEnd(moved);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  // Dragged edges stick to the playhead and to clip edges; Alt turns it off.
  const snapped = (ev: PointerEvent, edges: number[], dt: number) =>
    ev.altKey ? dt : snapDelta(edges, dt, [player.time, total, ...placed.map((p) => p.start)], 8 / pps);

  // Selects an item; returns whether it already was, so a click without a drag can clear it.
  const pick = (type: "segment" | "cue" | "text", id: string) => {
    const was = selection?.type === type && selection.id === id;
    onSelect({ type, id });
    return was;
  };

  const patchSegment = (base: TimelineData, id: string, patch: Partial<Segment>): TimelineData => ({
    ...base,
    segments: base.segments.map((s) => (s.id === id ? { ...s, ...patch } : s)),
  });

  const seekFromRuler = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    player.set({ playing: false, time: clamp(timeAt(e.clientX), 0, total) });
    const move = (ev: PointerEvent) => player.set({ time: clamp(timeAt(ev.clientX), 0, total) });
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const onSegmentDown = (e: React.PointerEvent, index: number) => {
    const base = timeline;
    const basePlaced = layout(base).placed;
    const me = basePlaced[index];
    const was = pick("segment", me.seg.id);
    let drop = index;
    startDrag(
      e,
      (dt, ev) => {
        const pointer = timeAt(ev.clientX);
        const others = basePlaced.filter((_, i) => i !== index);
        drop = others.findIndex((p) => pointer < p.start + p.length / 2);
        if (drop < 0) drop = others.length;
        setDrag({ id: me.seg.id, dx: dt * pps, drop });
      },
      (moved) => {
        setDrag(null);
        if (!moved && was) onSelect(null);
        if (!moved || drop === index) return;
        const segs = base.segments.filter((_, i) => i !== index);
        segs.splice(drop, 0, me.seg);
        commit({ ...base, segments: segs, manualOrder: true });
      },
    );
  };

  const onTrim = (e: React.PointerEvent, seg: Segment, edge: "in" | "out") => {
    const base = timeline;
    const start = placed.find((p) => p.seg.id === seg.id)?.start ?? 0;
    onSelect({ type: "segment", id: seg.id });
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, [edge === "in" ? start : start + seg.trimOut - seg.trimIn], raw);
        const patch =
          edge === "in"
            ? { trimIn: clamp(seg.trimIn + dt, 0, seg.trimOut - MIN_SEGMENT) }
            : { trimOut: clamp(seg.trimOut + dt, seg.trimIn + MIN_SEGMENT, seg.videoDuration) };
        setDraft(patchSegment(base, seg.id, patch));
      },
      (moved) => {
        if (moved) commit(latest.current);
        setDraft(null);
      },
    );
  };

  const onVoiceDown = (e: React.PointerEvent, seg: Segment) => {
    const base = timeline;
    onSelect({ type: "segment", id: seg.id });
    startDrag(
      e,
      (raw, ev) => {
        const from = narrationStart(placed.find((p) => p.seg.id === seg.id)!);
        const dt = snapped(ev, [from, from + (seg.audioDuration ?? 0)], raw);
        setDraft(moveVoice(base, seg.id, clamp(from + dt, 0, Math.max(from, total - (seg.audioDuration ?? 0)))));
      },
      (moved) => {
        if (moved) commit(latest.current);
        setDraft(null);
      },
    );
  };

  const onCueDown = (e: React.PointerEvent, cue: PlacedCue, mode: "move" | "start" | "end") => {
    const base = timeline;
    const picked = selectedCueIds(selection);
    if (mode === "move" && (e.shiftKey || e.ctrlKey || e.metaKey)) {
      e.stopPropagation();
      onSelect(cueSelection(picked.includes(cue.id) ? picked.filter((id) => id !== cue.id) : [...picked, cue.id]));
      return;
    }
    const was = picked.length === 1 && picked[0] === cue.id;
    const group = mode === "move" && picked.length > 1 && picked.includes(cue.id) ? cues.filter((c) => picked.includes(c.id)) : [cue];
    if (group.length === 1) onSelect(cueSelection([cue.id]));
    const from = Math.min(...group.map((c) => c.globalStart));
    const to = Math.max(...group.map((c) => c.globalEnd));
    const apply = (shift: number) => {
      // From the stored cue: the placed one also carries globalStart/globalEnd.
      const moved = new Map(group.map((c) => [c.id, anchorSubtitle(base, base.subtitles.find((s) => s.id === c.id)!, c.globalStart + shift, c.globalEnd + shift)]));
      setDraft({ ...base, subtitles: base.subtitles.map((c) => moved.get(c.id) ?? c) });
    };
    const resize = (g0: number, g1: number) => {
      const next = anchorSubtitle(base, base.subtitles.find((s) => s.id === cue.id)!, g0, g1, true);
      setDraft({ ...base, subtitles: base.subtitles.map((c) => (c.id === cue.id ? next : c)) });
    };
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, mode === "move" ? [from, to] : [mode === "start" ? cue.globalStart : cue.globalEnd], raw);
        if (mode === "move") apply(clamp(dt, -from, Math.max(-from, total - to)));
        else if (mode === "start") resize(clamp(cue.globalStart + dt, 0, cue.globalEnd - MIN_CUE), cue.globalEnd);
        else resize(cue.globalStart, clamp(cue.globalEnd + dt, cue.globalStart + MIN_CUE, total));
      },
      (moved) => {
        if (moved) commit(latest.current);
        else if (was && mode === "move") onSelect(null);
        setDraft(null);
      },
    );
  };

  const onCueLaneDown = (e: React.PointerEvent) => {
    if (e.target !== e.currentTarget) return;
    const t0 = timeAt(e.clientX);
    const kept = e.shiftKey || e.ctrlKey || e.metaKey ? selectedCueIds(selection) : [];
    startDrag(
      e,
      (_dt, ev) => {
        const t1 = timeAt(ev.clientX);
        const [a, b] = t0 < t1 ? [t0, t1] : [t1, t0];
        setMarquee({ a, b });
        const hit = cues.filter((c) => c.globalEnd > a && c.globalStart < b).map((c) => c.id);
        onSelect(cueSelection([...new Set([...kept, ...hit])]));
      },
      (moved) => {
        setMarquee(null);
        if (!moved && !kept.length) onSelect(null);
      },
    );
  };

  const onTextDown = (e: React.PointerEvent, item: PlacedText, mode: "move" | "start" | "end") => {
    const base = timeline;
    const was = pick("text", item.id);
    const apply = (g0: number, g1: number) => {
      const next: TextClip = anchorCue(base, item, g0, g1, mode !== "move");
      setDraft({ ...base, texts: base.texts.map((x) => (x.id === item.id ? { ...x, segmentId: next.segmentId, start: next.start, end: next.end } : x)) });
    };
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, mode === "move" ? [item.globalStart, item.globalEnd] : [mode === "start" ? item.globalStart : item.globalEnd], raw);
        if (mode === "move") {
          const len = item.globalEnd - item.globalStart;
          const g0 = clamp(item.globalStart + dt, 0, Math.max(0, total - len));
          apply(g0, g0 + len);
        } else if (mode === "start") {
          apply(clamp(item.globalStart + dt, 0, item.globalEnd - MIN_CUE), item.globalEnd);
        } else {
          apply(item.globalStart, clamp(item.globalEnd + dt, item.globalStart + MIN_CUE, total));
        }
      },
      (moved) => {
        if (moved) commit(latest.current);
        else if (was && mode === "move") onSelect(null);
        setDraft(null);
      },
    );
  };

  const addCueAt = (time: number) => {
    const at = layout(timeline).placed.find((p) => time < p.start + p.length) ?? placed[placed.length - 1];
    if (!at) return;
    const cue = anchorCue(
      timeline,
      { id: newId(), segmentId: at.seg.id, start: 0, end: 0, text: t`New subtitle` },
      time,
      time + 2,
    );
    commit({ ...timeline, subtitles: [...timeline.subtitles, cue] });
    onSelect({ type: "cue", id: cue.id });
  };

  const step = rulerStep(pps);
  const ticks = Array.from({ length: Math.ceil(width / pps / step) + 1 }, (_, i) => i * step);

  const dropX =
    drag && placed.length
      ? (() => {
          const others = placed.filter((p) => p.seg.id !== drag.id);
          const at = others[drag.drop];
          return (at ? at.start : others.length ? others[others.length - 1].start + others[others.length - 1].length : 0) * pps;
        })()
      : null;

  const laneLabel = "sticky left-0 z-20 flex items-center justify-center bg-zinc-50 dark:bg-[#09090b] text-zinc-400 dark:text-zinc-500";
  const TEXT_TONE = {
    fuchsia: { box: "top-1 bottom-1 leading-[22px] bg-fuchsia-500/15", on: "ring-2 ring-fuchsia-500", off: "ring-1 ring-fuchsia-500/30", grip: "bg-fuchsia-500" },
    amber: { box: "top-0.5 bottom-0.5 leading-[20px] bg-amber-500/15", on: "ring-2 ring-amber-500", off: "ring-1 ring-amber-500/30", grip: "bg-amber-500" },
  };
  // Resize handles of the selected item, outside it so even a short one keeps its whole body for moving.
  const handles = (from: number, to: number, box: string, color: string, onDown: (e: React.PointerEvent, edge: "start" | "end") => void) =>
    (["start", "end"] as const).map((edge) => (
      <div
        key={edge}
        data-handle={edge}
        onPointerDown={(e) => onDown(e, edge)}
        className={`absolute ${box} z-10 w-2 rounded-sm cursor-ew-resize ${color}`}
        style={{ left: edge === "start" ? Math.max(0, from * pps - 8) : to * pps }}
      />
    ));

  const textBlock = (x: PlacedText, tone: keyof typeof TEXT_TONE) => {
    const c = TEXT_TONE[tone];
    const selected = selection?.type === "text" && selection.id === x.id;
    return (
      <Fragment key={x.id}>
      <div
        onPointerDown={(e) => onTextDown(e, x, "move")}
        onContextMenu={(e) => {
          onSelect({ type: "text", id: x.id });
          props.onTextMenu(e, x);
        }}
        className={`absolute ${c.box} rounded-md px-1.5 text-[11px] truncate cursor-grab text-zinc-800 dark:text-zinc-100 ${selected ? c.on : c.off}`}
        style={{ left: x.globalStart * pps, width: Math.max(6, (x.globalEnd - x.globalStart) * pps - 1) }}
      >
        <span className="font-semibold">{x.title.text}</span>
        {x.subtitle.text && <span className="opacity-70"> · {x.subtitle.text}</span>}
      </div>
      {selected && handles(x.globalStart, x.globalEnd, "top-0.5 bottom-0.5", c.grip, (e, edge) => onTextDown(e, x, edge))}
      </Fragment>
    );
  };

  return (
    <div
      ref={scroller}
      className="relative flex-1 min-h-0 overflow-auto custom-scrollbar bg-zinc-50 dark:bg-[#09090b] select-none"
      // A press on empty space (no clip, cue or title under it) clears the selection.
      onPointerDown={(e) => {
        const el = e.target as HTMLElement;
        if (el === e.currentTarget || el === lanesRef.current || el.dataset.lane || el.dataset.row) onSelect(null);
      }}
      onWheel={(e) => {
        if (!e.ctrlKey) return;
        e.preventDefault();
        props.onZoom(clamp(pps * (e.deltaY < 0 ? 1.15 : 1 / 1.15), 3, 240));
      }}
    >
      <div ref={lanesRef} className="relative" style={{ width, minWidth: "100%" }}>
        <Playhead scroller={scroller} pps={pps} />

        <div className="relative flex border-b border-zinc-200/70 dark:border-white/5 cursor-pointer" style={{ height: LANE.ruler }} onPointerDown={seekFromRuler}>
          <div className={laneLabel} style={{ width: LABEL_W }} />
          <div className="relative flex-1">
            {ticks.map((s) => (
              <div key={s} className="absolute top-0 bottom-0 border-l border-zinc-200 dark:border-white/10 pl-1.5 text-[10px] tabular-nums text-zinc-400 pointer-events-none" style={{ left: s * pps }}>
                <span className="leading-[26px]">{formatTime(s, false)}</span>
              </div>
            ))}
          </div>
        </div>

        <div
          className="relative flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: LANE.video }}
          data-row
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "video")}
        >
          <div className={laneLabel} style={{ width: LABEL_W }}>
            <Video className="w-3.5 h-3.5" />
          </div>
          <div className="relative flex-1" data-lane="video">
            {placed.map((p, i) => {
              const dragging = drag?.id === p.seg.id;
              const selected = selection?.type === "segment" && selection.id === p.seg.id;
              const thumb = mediaUrl(projectDir, p.seg.video);
              return (
                <div
                  key={p.seg.id}
                  onPointerDown={(e) => onSegmentDown(e, i)}
                  onContextMenu={(e) => {
                    onSelect({ type: "segment", id: p.seg.id });
                    props.onSegmentMenu(e, p.seg);
                  }}
                  className={`group/seg absolute top-1.5 bottom-1.5 rounded-lg overflow-hidden bg-zinc-200 dark:bg-zinc-800 cursor-grab active:cursor-grabbing transition-none ${
                    selected ? "ring-2 ring-navi" : "ring-1 ring-black/10 dark:ring-white/10"
                  } ${dragging ? "z-40 opacity-80 shadow-lg" : ""}`}
                  style={{
                    left: p.start * pps + 1,
                    width: Math.max(8, p.length * pps - 2),
                    transform: dragging ? `translateX(${drag!.dx}px)` : undefined,
                  }}
                >
                  <video src={`${thumb}#t=${p.seg.trimIn + 0.1}`} preload="metadata" muted playsInline className="absolute inset-0 w-full h-full object-cover opacity-60 pointer-events-none" />
                  <div className={`absolute left-0 top-0 bottom-0 w-1 ${kindColor[p.seg.kind]}`} />
                  <div className="absolute inset-x-2 top-1 flex items-center gap-1 text-[11px] font-medium text-zinc-900 dark:text-white drop-shadow-sm pointer-events-none">
                    <span className="truncate">{p.seg.label}</span>
                    {p.seg.muted && <VolumeX className="w-3 h-3 shrink-0" />}
                  </div>
                  <div className="absolute left-2 bottom-1 text-[10px] tabular-nums text-zinc-700 dark:text-zinc-200 pointer-events-none">{p.length.toFixed(1)}s</div>
                  {p.seg.fadeIntoNext > 0 && (
                    <div className="absolute right-0 bottom-0 w-4 h-4 bg-navi/70 pointer-events-none" style={{ clipPath: "polygon(100% 0,100% 100%,0 100%)" }} title={t`Fades into the next clip`} />
                  )}
                  {props.busyJob && isBusyClip(p.seg, props.busyJob) && (
                    <div className="absolute inset-0 z-10 flex items-center justify-center gap-1.5 bg-black/45 text-[11px] font-medium text-white pointer-events-none" title={t`Making this stop again...`}>
                      <Loader2 className="w-3.5 h-3.5 shrink-0 animate-spin" />
                      {p.length * pps > 110 && <span className="truncate">{t`Making this stop again...`}</span>}
                    </div>
                  )}
                </div>
              );
            })}
            {!drag &&
              placed
                .filter((p) => selection?.type === "segment" && selection.id === p.seg.id)
                .map((p) => handles(p.start, p.start + p.length, "top-1.5 bottom-1.5", "bg-navi", (e, edge) => onTrim(e, p.seg, edge === "start" ? "in" : "out")))}
            {dropX !== null && <div className="absolute top-0 bottom-0 w-0.5 bg-navi z-40 pointer-events-none" style={{ left: dropX }} />}
            {!placed.length && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`No clips yet`}</div>}
          </div>
        </div>

        <div className="relative flex border-b border-zinc-200/70 dark:border-white/5" style={{ height: LANE.voice }} data-row>
          <div
            className={`${laneLabel} cursor-context-menu hover:text-zinc-600 dark:hover:text-zinc-300`}
            style={{ width: LABEL_W }}
            title={t`Right-click: every narration's sentences`}
            onContextMenu={(e) => props.onLaneMenu(e, 0, "voice")}
          >
            <Volume2 className="w-3.5 h-3.5" />
          </div>
          <div className="relative flex-1" data-lane="voice">
            {placed
              .filter((p) => p.seg.audio)
              .map((p) => (
                <div
                  key={p.seg.id}
                  onPointerDown={(e) => onVoiceDown(e, p.seg)}
                  onContextMenu={(e) => {
                    onSelect({ type: "segment", id: p.seg.id });
                    props.onSegmentMenu(e, p.seg);
                  }}
                  title={isUnlinked(p.seg) ? t`Unlinked: drag it anywhere` : t`Drag to shift the narration`}
                  className={`absolute top-1 bottom-1 rounded-md cursor-grab active:cursor-grabbing text-[10px] leading-[18px] px-1.5 truncate ${
                    p.seg.muted
                      ? "bg-zinc-300/60 dark:bg-zinc-700/60 text-zinc-500"
                      : isUnlinked(p.seg)
                        ? "bg-amber-500/25 text-amber-800 dark:text-amber-300 ring-1 ring-amber-500/50 z-10"
                        : "bg-emerald-500/25 text-emerald-800 dark:text-emerald-300 ring-1 ring-emerald-500/40"
                  }`}
                  style={{ left: narrationStart(p) * pps, width: Math.max(6, (p.seg.audioDuration ?? 0) * pps - 2) }}
                >
                  {isUnlinked(p.seg) && <UnlinkIcon className="inline w-2.5 h-2.5 mr-1 -mt-px" />}
                  {p.seg.label}
                </div>
              ))}
          </div>
        </div>

        <div
          className="relative flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: LANE.text }}
          data-row
          onDoubleClick={(e) => {
            if (e.target === e.currentTarget || (e.target as HTMLElement).dataset.lane) props.onAddText(timeAt(e.clientX));
          }}
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "text")}
        >
          <div className={laneLabel} style={{ width: LABEL_W }}>
            <Type className="w-3.5 h-3.5" />
          </div>
          <div className="relative flex-1" data-lane="text">
            {texts.map((x) => textBlock(x, "fuchsia"))}

            {!texts.length && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`Double-click to add a title`}</div>}
          </div>
        </div>

        <div className="relative flex border-b border-zinc-200/70 dark:border-white/5" style={{ height: LANE.credit }} data-row>
          <div className={laneLabel} style={{ width: LABEL_W }} title={t`Photo credits`}>
            <Info className="w-3.5 h-3.5" />
          </div>
          <div className="relative flex-1" data-lane="credit">
            {credits.map((x) => textBlock(x, "amber"))}
            {!credits.length && (
              <div className="absolute inset-0 flex items-center px-3 text-[11px] text-zinc-400 pointer-events-none">
                {t`Photo credits typed in the stop editor appear here after Generate`}
              </div>
            )}
          </div>
        </div>

        <div
          className="relative flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: LANE.subtitle }}
          data-row
          onDoubleClick={(e) => {
            if (e.target === e.currentTarget || (e.target as HTMLElement).dataset.lane) addCueAt(timeAt(e.clientX));
          }}
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "subtitle")}
        >
          <div className={laneLabel} style={{ width: LABEL_W }}>
            <Subtitles className="w-3.5 h-3.5" />
          </div>
          <div className="relative flex-1" data-lane="subtitle" onPointerDown={onCueLaneDown}>
            {marquee && <div className="absolute top-0 bottom-0 bg-navi/10 border border-navi/50 rounded-sm pointer-events-none" style={{ left: marquee.a * pps, width: (marquee.b - marquee.a) * pps }} />}
            {cues.map((c) => {
              const selected = pickedCues.has(c.id);
              return (
                <div
                  key={c.id}
                  onPointerDown={(e) => onCueDown(e, c, "move")}
                  onContextMenu={(e) => {
                    if (!pickedCues.has(c.id)) onSelect(cueSelection([c.id]));
                    props.onCueMenu(e, c);
                  }}
                  className={`absolute top-1 bottom-1 rounded-md px-1.5 text-[11px] leading-[22px] truncate cursor-grab bg-navi/15 text-zinc-800 dark:text-zinc-100 ${
                    selected ? "ring-2 ring-navi" : "ring-1 ring-navi/30"
                  }`}
                  style={{ left: c.globalStart * pps, width: Math.max(6, (c.globalEnd - c.globalStart) * pps - 1) }}
                >
                  {c.unlinked && <UnlinkIcon className="inline w-2.5 h-2.5 mr-1 -mt-px" />}
                  {c.style && <span title={t`Has its own style`} className="inline-block w-1.5 h-1.5 mr-1 mb-px rounded-full bg-amber-500 align-middle" />}
                  {c.text}
                </div>
              );
            })}
            {pickedCues.size === 1 &&
              cues
                .filter((c) => pickedCues.has(c.id))
                .map((c) => handles(c.globalStart, c.globalEnd, "top-1 bottom-1", "bg-navi", (e, edge) => onCueDown(e, c, edge)))}
            {!cues.length && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`Double-click to add a subtitle`}</div>}
          </div>
        </div>

        <div className="relative flex" style={{ height: LANE.music }} data-row onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "music")}>
          <div className={laneLabel} style={{ width: LABEL_W }}>
            <Music className="w-3.5 h-3.5" />
          </div>
          <div className="relative flex-1" data-lane="music">
            {timeline.music && (
              <div className="absolute top-1 bottom-1 left-0 rounded-md bg-violet-500/20 ring-1 ring-violet-500/40 text-[10px] leading-[18px] px-1.5 truncate text-violet-800 dark:text-violet-300" style={{ width: Math.max(20, total * pps) }}>
                {timeline.music.label}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
