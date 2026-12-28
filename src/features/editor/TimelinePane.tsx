import { useEffect, useMemo, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { AUDIO_DRAG, MEDIA_DRAG } from "./MediaPanel";
import { ClipStill } from "./ClipStill";
import { standIn } from "./BackgroundStatus";
import { useBackground } from "../../hooks/useBackgroundWork";
import { type Doing, doingOf } from "../../services/background";
import { ChevronsRightLeft, Loader2, Plus, UnlinkIcon, VolumeX } from "../../components/ui/icons";
import { patchOverlay } from "./overlays";
import { type Keyed, keyedOf, type KeyedPatch, patchKeyed, removeKeys, textSpan, volumeAt, within } from "./keyed";
import { type Keys, lifted, retimed, withKey } from "./keyframes";
import { KeyMarks, KEYS_H, loudest, VolumeLine } from "./KeyMarks";
import { type RouteClip, clipFiles, isBusyClip } from "../../services/stopRegen";
import {
  genOf,
  isPending,
  isSong,
  isVoice,
  soundLane,
  layout,
  MIN_CUE,
  newId,
  placedCues,
  PlacedCue,
  placedTexts,
  PlacedText,
  type Overlay,
  overlayStartAt,
  placeCue,
  placedOverlays,
  type PlacedOverlay,
  placedSounds,
  type PlacedSound,
  speakingAt,
  voiceKey,
  voiceOf,
  segmentAt,
  Segment,
  SegmentKind,
  TimelineData,
  dropTarget,
  type DropTarget,
  snapShift,
  snapTime,
  splitAt,
  splitOverlay,
  edgeScrollStep,
  layerCount,
  type LayerKind,
  laneOff,
  listed,
  moveRow,
  orderedRows,
  speedOf,
} from "./model";
import { moveSentence, moveSound, overlappingVoices, partsOf, patchSound, resizeClip, sentenceSpan, sentencesOn, splitSound, trimSound } from "./audio";
import { cardLabel } from "./cards";
import { LANE_HEAD_W, LaneHead } from "./LaneHead";
import { Tip } from "../../components/ui/Tip";
import { formatTime, mediaUrl, player, usePlayerTime, usePlaying } from "./player";
import { useClipTitle } from "./useClipTitle";
import { useWorkspace } from "../../hooks/useWorkspace";

export type Selection = { type: "segment" | "text" | "overlay"; id: string } | { type: "sound"; id: string; sentence?: number } | { type: "cue"; id: string; ids?: string[] } | null;

export const selectedCueIds = (s: Selection): string[] => (s?.type === "cue" ? (s.ids ?? [s.id]) : []);
export const cueSelection = (ids: string[]): Selection => (ids.length ? { type: "cue", id: ids[0], ids } : null);
export type Lane = "video" | "voice" | "overlay" | "text" | "subtitle" | "music";

interface PaneProps {
  timeline: TimelineData;
  projectDir: string;
  selection: Selection;
  pps: number;
  /** A click cuts the clip, sound or banner under it. */
  razor?: boolean;
  onZoom: (pps: number) => void;
  onSelect: (s: Selection) => void;
  setDraft: (t: TimelineData | null) => void;
  commit: (t: TimelineData) => void;
  /** A change to a walk's card, for this walk or all. */
  onCardEdit: (id: string, patch: Partial<Overlay>) => void;
  onSegmentMenu: (e: React.MouseEvent, seg: Segment) => void;
  onRemoveClips: (ids: string[]) => void;
  onSoundMenu: (e: React.MouseEvent, sound: PlacedSound, sentence?: number) => void;
  onCueMenu: (e: React.MouseEvent, cue: PlacedCue) => void;
  onTextMenu: (e: React.MouseEvent, text: PlacedText) => void;
  onOverlayMenu: (e: React.MouseEvent, overlay: PlacedOverlay) => void;
  onJoinMenu: (e: React.MouseEvent, id: string) => void;
  onLaneMenu: (e: React.MouseEvent, time: number, lane: Lane, track?: number) => void;
  onAddText: (time: number, track?: number) => void;
  onAddLayer: (e: React.MouseEvent) => void;
  /** A file dragged from the media panel was dropped on the video track. */
  onMediaDrop: (rel: string, target: DropTarget) => void;
  /** The same, dropped on the overlay track: B-roll from that time. */
  onBrollDrop: (rel: string, time: number, track: number) => void;
  /** An audio file from the media panel dropped on the music track. */
  onMusicDrop: (rel: string, time: number) => void;
  /** The same, dropped at a time: on an audio layer, or (no track) on the first layer free there. */
  onSoundDrop: (rel: string, time: number, track?: number) => void;
  /** The stop being made again ("Make again for this stop"): its clips show a spinner. */
  busyJob?: { index: number | RouteClip; kind: string; leg?: number } | null;
}

const LABEL_W = LANE_HEAD_W;
const GUTTER = 120;
const SNAP_PX = 8;
const LANE = { ruler: 26, video: 68, voice: 26, overlay: 34, text: 34, credit: 26, subtitle: 34, music: 26, addLayer: 28 };
const SOUND_LANE = 30;
// The voice lane, as the `track` of a sound.
const NARRATION_TRACK = -2;
// Lanes plus room for the horizontal scrollbar; past about three added layers the lanes scroll.
export const timelineHeight = (t: TimelineData) =>
  Object.values(LANE).reduce((a, b) => a + b, 0) +
  48 +
  Math.min(100, (layerCount(t, "video") - 1) * LANE.overlay + (layerCount(t, "text") - 1) * LANE.text + (layerCount(t, "subtitle") - 1) * LANE.subtitle + layerCount(t, "audio") * SOUND_LANE);

const ADD_ROW = 900;
const layersOf = (t: TimelineData, kind: LayerKind) => Array.from({ length: layerCount(t, kind) }, (_, i) => i);
const trackUnder = (ev: PointerEvent, kind: LayerKind): { track: number } | null => {
  const layer = document.elementFromPoint(ev.clientX, ev.clientY)?.closest<HTMLElement>(`[data-layer^="${kind}:"]`)?.dataset.layer;
  return layer ? { track: +layer.split(":")[1] } : null;
};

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
  const { waypoints } = useWorkspace();
  const work = useBackground();
  const voiceText = (doing: Doing) => (doing === "making" ? t`Generating` : doing === "failed" ? t`Could not generate this` : t`Waiting`);
  const titleOf = useClipTitle();
  const latest = useRef(timeline);
  latest.current = timeline;

  // Not onWheel: React listens passively, so the page would scroll as well.
  const onWheel = useRef<(e: WheelEvent) => void>(() => undefined);
  onWheel.current = (e) => {
    const el = scroller.current!;
    if (e.ctrlKey) {
      e.preventDefault();
      props.onZoom(clamp(pps * (e.deltaY < 0 ? 1.15 : 1 / 1.15), 3, 240));
      return;
    }
    if (!e.shiftKey) return;
    e.preventDefault();
    el.scrollLeft += e.deltaX || e.deltaY;
  };
  useEffect(() => {
    const el = scroller.current!;
    const listen = (e: WheelEvent) => onWheel.current(e);
    el.addEventListener("wheel", listen, { passive: false });
    return () => el.removeEventListener("wheel", listen);
  }, []);

  const { placed, total } = useMemo(() => layout(timeline), [timeline]);
  const cues = useMemo(() => placedCues(listed(timeline), placed), [timeline, placed]);
  const sounds = useMemo(() => placedSounds(timeline, placed), [timeline, placed]);
  const voices = useMemo(() => sounds.filter(isVoice), [sounds]);
  const overlapping = useMemo(() => overlappingVoices(sounds), [sounds]);
  const soundTitle = (s: PlacedSound) => {
    const named = titleOf({ label: s.label, video: s.path });
    const clip = named === s.label && s.role && s.link && timeline.segments.find((x) => x.id === s.link!.clip);
    return clip ? titleOf(clip) : named;
  };
  const guessedVoices = useMemo(() => new Set(timeline.segments.filter((s) => s.voice).map((s) => s.id)), [timeline.segments]);
  const allTexts = useMemo(() => placedTexts(listed(timeline), placed), [timeline, placed]);
  // Photo credits get their own lane under the titles.
  const texts = allTexts.filter((x) => x.kind !== "credit");
  const credits = allTexts.filter((x) => x.kind === "credit");
  const width = Math.max(total * pps + GUTTER, 600);

  const [mediaDrop, setMediaDrop] = useState<DropTarget | null>(null);
  const timeAt = (clientX: number) => {
    const rect = lanesRef.current?.getBoundingClientRect();
    return rect ? Math.max(0, (clientX - rect.left - LABEL_W) / pps) : 0;
  };

  const startDrag = (e: React.PointerEvent, onMove: (dt: number, ev: PointerEvent) => void, onEnd: (moved: boolean) => void) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const x0 = e.clientX;
    const y0 = e.clientY;
    const el = scroller.current;
    const scroll0 = el?.scrollLeft ?? 0;
    let moved = false;
    let last: PointerEvent | null = null;
    let frame = 0;
    const report = (ev: PointerEvent) => onMove((ev.clientX - x0 + (el?.scrollLeft ?? scroll0) - scroll0) / pps, ev);
    // Held near the left or right edge, the timeline scrolls on and the item follows.
    const tick = () => {
      frame = 0;
      if (!el || !last) return;
      const r = el.getBoundingClientRect();
      const before = el.scrollLeft;
      el.scrollLeft += edgeScrollStep(last.clientX, r.left + LABEL_W, r.right);
      if (el.scrollLeft === before) return;
      report(last);
      frame = requestAnimationFrame(tick);
    };
    const move = (ev: PointerEvent) => {
      // Up or down counts too: tracks, and items going to another track, are dragged that way.
      if (!moved && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 3) return;
      moved = true;
      last = ev;
      report(ev);
      if (!frame) frame = requestAnimationFrame(tick);
    };
    const up = () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      onEnd(moved);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const snapped = (ev: PointerEvent, dt: number, edges: number[]) =>
    ev.altKey ? dt : snapShift(dt, edges, [player.time, total, ...placed.map((p) => p.start)], SNAP_PX / pps);

  // Selects an item; returns whether it already was, so a click without a drag can clear it.
  const pick = (type: "segment" | "cue" | "text", id: string) => {
    const was = selection?.type === type && selection.id === id;
    onSelect({ type, id });
    return was;
  };

  const cutHere = (e: React.PointerEvent) => {
    const on = props.razor && e.button === 0 ? (e.target as HTMLElement).closest<HTMLElement>("[data-clip], [data-sound], [data-overlay]") : null;
    if (!on) return;
    e.preventDefault();
    e.stopPropagation();
    const at = timeAt(e.clientX);
    const time = e.altKey ? at : snapTime(at, [player.time], SNAP_PX / pps);
    const { clip, sound: heard, overlay } = on.dataset;
    const next = clip ? splitAt(timeline, time) : heard ? splitSound(timeline, heard, time) : splitOverlay(timeline, overlay!, time);
    if (next) commit(next);
  };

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
        commit({ ...base, segments: segs });
      },
    );
  };

  const onTrim = (e: React.PointerEvent, seg: Segment, edge: "in" | "out") => {
    const base = timeline;
    onSelect({ type: "segment", id: seg.id });
    startDrag(
      e,
      (dt, ev) => {
        // Either edge moves the clip's end: the track has no gaps.
        const next = resizeClip(base, seg.id, edge, dt);
        const p = layout(next).placed.find((x) => x.seg.id === seg.id)!;
        const off = ev.altKey ? 0 : snapShift(0, [p.start + p.length], [player.time], SNAP_PX / pps);
        setDraft(off ? resizeClip(base, seg.id, edge, dt + (edge === "in" ? -off : off)) : next);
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
    const kept = new Map(base.subtitles.map((c) => [c.id, c]));
    const apply = (shift: number, onto: { track: number } | null) => {
      const moved = new Map(group.map((c) => [c.id, { ...placeCue(base, kept.get(c.id)!, c.globalStart + shift, c.globalEnd + shift), ...(group.length === 1 ? onto : null) }]));
      setDraft({ ...base, subtitles: base.subtitles.map((c) => moved.get(c.id) ?? c) });
    };
    const resize = (g0: number, g1: number) => {
      const next = placeCue(base, kept.get(cue.id)!, g0, g1, true);
      setDraft({ ...base, subtitles: base.subtitles.map((c) => (c.id === cue.id ? next : c)) });
    };
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, raw, mode === "move" ? [from, to] : [mode === "start" ? cue.globalStart : cue.globalEnd]);
        if (mode === "move") apply(clamp(dt, -from, Math.max(-from, total - to)), trackUnder(ev, "subtitle"));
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
    const apply = (g0: number, g1: number, onto: { track: number } | null = null) => {
      const next = textSpan(base, item, g0, g1, mode);
      setDraft({ ...base, texts: base.texts.map((x) => (x.id === item.id ? { ...x, ...onto, ...next } : x)) });
    };
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, raw, mode === "move" ? [item.globalStart, item.globalEnd] : [mode === "start" ? item.globalStart : item.globalEnd]);
        if (mode === "move") {
          const len = item.globalEnd - item.globalStart;
          const g0 = clamp(item.globalStart + dt, 0, Math.max(0, total - len));
          apply(g0, g0 + len, item.kind === "credit" ? null : trackUnder(ev, "text"));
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

  // Overlays up at the same time on one track share its height in rows.
  const overlayTracks = useMemo(() => {
    const all = placedOverlays(listed(timeline), placed, true).sort((a, b) => a.globalStart - b.globalStart);
    return layersOf(timeline, "video").map((track) => {
      const ends: number[] = [];
      const rows = all
        .filter((o) => (o.track ?? 0) === track)
        .map((o) => {
          const free = ends.findIndex((end) => end <= o.globalStart + 0.01);
          const row = free < 0 ? ends.length : free;
          ends[row] = o.globalEnd;
          return { o, row };
        });
      return { rows, count: Math.max(1, ends.length) };
    });
  }, [timeline, placed]);

  const onOverlayDown = (e: React.PointerEvent, item: PlacedOverlay, mode: "move" | "start" | "end") => {
    const base = timeline;
    const was = selection?.type === "overlay" && selection.id === item.id;
    onSelect({ type: "overlay", id: item.id });
    // So it is on the preview to drag.
    if (player.time < item.globalStart || player.time >= item.globalEnd) player.set({ playing: false, time: item.globalStart });
    const home = placed.find((p) => p.seg.id === item.segmentId)!.start;
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, raw, mode === "move" ? [item.globalStart, item.globalEnd] : [mode === "start" ? item.globalStart : item.globalEnd]);
        let patch: Partial<Overlay>;
        if (mode === "move") {
          const g0 = clamp(item.globalStart + dt, 0, Math.max(0, total - MIN_CUE));
          const p = segmentAt(placed, g0)!;
          patch = { ...trackUnder(ev, "video"), segmentId: p.seg.id, start: g0 - p.start, end: g0 - p.start + (item.end - item.start) };
        } else if (mode === "start") {
          patch = overlayStartAt(item, clamp(item.globalStart + dt, home, item.globalEnd - MIN_CUE) - home);
        } else {
          patch = { end: clamp(item.globalEnd + dt, item.globalStart + MIN_CUE, total) - home };
        }
        setDraft(patchOverlay(base, item.id, patch));
      },
      (moved) => {
        if (moved) commit(latest.current);
        else if (was && mode === "move") onSelect(null);
        setDraft(null);
      },
    );
  };

  const sound = selection?.type === "sound" ? selection : null;
  const soundPicked = sound && partsOf(timeline, sound.id)[0];
  const isPicked = (s: PlacedSound) => !!soundPicked && voiceKey(soundPicked) === voiceKey(s);

  // The first click picks a whole voice, the next one a sentence of it; dragging moves what is picked.
  const onSoundDown = (e: React.PointerEvent, item: PlacedSound, mode: "move" | "start" | "end", sentence?: number) => {
    const base = timeline;
    const id = voiceKey(item);
    const whole = isPicked(item) && sound!.sentence === undefined;
    const one = isPicked(item) && !whole && mode === "move" ? sentence : undefined;
    const was = whole || (one !== undefined && one === sound!.sentence);
    if (!was || (whole && sentence === undefined)) onSelect(one === undefined ? { type: "sound", id } : { type: "sound", id, sentence: one });
    const { from, to } = sentence === undefined ? { from: item.globalStart, to: item.globalStart + item.length } : sentenceSpan(item, sentence);
    startDrag(
      e,
      (raw, ev) => {
        const dt = snapped(ev, raw, mode === "move" ? [from, to] : [mode === "start" ? from : to]);
        if (mode !== "move") return setDraft(trimSound(base, item.id, mode, (mode === "start" ? from : to) + dt));
        if (one !== undefined) return setDraft(moveSentence(base, item.id, one, from + dt));
        const onto = trackUnder(ev, "audio");
        const next = moveSound(base, item.id, clamp(item.globalStart + dt, 0, Math.max(0, total - MIN_CUE)));
        setDraft(onto && !isSong(item) && !(onto.track < 0 && item.track < 0) ? patchSound(next, item.id, onto) : next);
      },
      (moved) => {
        if (moved) commit(latest.current);
        else if (was && mode === "move") onSelect(whole && sentence !== undefined ? { type: "sound", id, sentence } : null);
        setDraft(null);
      },
    );
  };

  const keyed = useMemo(() => keyedOf(timeline, selection), [timeline, selection]);
  const keyedLane = keyed && (keyed.type === "sound" ? soundLane(keyed.item as PlacedSound) : keyed.type === "text" && (keyed.item as PlacedText).kind === "credit" ? "credit" : `${keyed.type === "text" ? "text" : "video"}:${(keyed.item as Overlay).track ?? 0}`);
  const tall = (key: string, height: number) => (key === keyedLane ? height + KEYS_H : height);
  const saveKeyed = (k: Keyed, base: TimelineData, patch: KeyedPatch) => ((k.item as Overlay).card ? props.onCardEdit(k.id, patch) : commit(patchKeyed(base, k, patch)));
  /** `change(px right, px down)` of what has keyframes while dragging; `clicked` when it was not dragged. */
  const dragKeyed = (e: React.PointerEvent, change: (dt: number, dy: number, ev: PointerEvent) => KeyedPatch, clicked?: () => void) => {
    const [base, k, y0] = [timeline, keyed!, e.clientY];
    let patch: KeyedPatch = {};
    startDrag(
      e,
      (dt, ev) => setDraft(patchKeyed(base, k, (patch = change(dt, ev.clientY - y0, ev)))),
      (moved) => {
        setDraft(null);
        if (!moved) return clicked?.();
        saveKeyed(k, base, patch);
      },
    );
  };
  const perPx = (s: PlacedSound) => loudest(s) / (tall(soundLane(s), soundLane(s).startsWith("audio") ? SOUND_LANE : LANE[soundLane(s) as "voice" | "music"]) - 8);
  const onKeyMark = (e: React.PointerEvent, at: number) => {
    const k = keyed!;
    const was = k.global(at)!;
    dragKeyed(
      e,
      (dt, dy, ev) => {
        const to = k.local(within(k, was + snapped(ev, dt, [was])));
        const keys: Keys = retimed(k.keys, at, to);
        if (k.type !== "sound") return { keys };
        const s = k.item as PlacedSound;
        return { keys: { volume: withKey(keys.volume, to, [clamp(k.value("volume", was)[0] - dy * perPx(s), 0, loudest(s))]) } };
      },
      () => player.set({ time: was }),
    );
  };
  const volumeLines = (lane: string) =>
    lane === keyedLane && keyed!.type === "sound" && sounds.filter(isPicked).map((s) => {
      const list = keyed!.keys.volume;
      return (
        <VolumeLine
          key={s.id}
          sound={s}
          pps={pps}
          onDown={(e) => {
            const at = keyed!.local(within(keyed!, timeAt(e.clientX)));
            dragKeyed(e, (_dt, dy) => (list?.length ? { keys: { volume: lifted(list, at, -dy * perPx(s), loudest(s)) } } : { volume: clamp(s.volume - dy * perPx(s), 0, loudest(s)) }));
          }}
          onAdd={(e) => {
            const time = within(keyed!, timeAt(e.clientX));
            commit(patchKeyed(timeline, keyed!, { keys: { volume: withKey(list, keyed!.local(time), [volumeAt(s, time)]) } }));
          }}
          onMenu={(e) => props.onSoundMenu(e, s)}
        />
      );
    });
  const keyMarks = (lane: string) => lane === keyedLane && <KeyMarks keyed={keyed!} pps={pps} onDown={onKeyMark} onRemove={(at) => saveKeyed(keyed!, timeline, removeKeys(keyed!, keyed!.props, keyed!.global(at)!, at))} />;

  // Takes a file from the media panel's Audio group.
  const soundDrop = (track?: number) => ({
    onDragOver: (e: React.DragEvent) => {
      if (!e.dataTransfer.types.includes(AUDIO_DRAG)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    },
    onDrop: (e: React.DragEvent) => {
      const rel = e.dataTransfer.getData(AUDIO_DRAG);
      if (!rel) return;
      e.preventDefault();
      props.onSoundDrop(rel, clamp(timeAt(e.clientX), 0, total), track);
    },
  });

  const addCueAt = (time: number, track: number) => {
    const at = layout(timeline).placed.find((p) => time < p.start + p.length) ?? placed[placed.length - 1];
    if (!at) return;
    const cue = placeCue(
      timeline,
      // An added track starts at the top, clear of the narration's subtitles.
      { id: newId(), start: 0, end: 0, text: t`New subtitle`, ...(track ? { track, style: { position: "top" as const } } : {}) },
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

  const laneLabel = "sticky left-0 z-20 flex items-center justify-center bg-panel text-zinc-400 dark:text-zinc-500 text-[10px] font-semibold";
  const rows = orderedRows(timeline);
  const row = (key: string) => ({ order: 100 + rows.indexOf(key) });
  const onLabelDown = (e: React.PointerEvent) => {
    const key = e.currentTarget.closest<HTMLElement>("[data-rowkey]")?.dataset.rowkey;
    if (!key || (e.target as HTMLElement).closest("button")) return;
    let next = timeline;
    startDrag(
      e,
      (_dt, ev) => {
        const over = Array.from(lanesRef.current?.querySelectorAll<HTMLElement>("[data-rowkey]") ?? []).find((el) => {
          const r = el.getBoundingClientRect();
          return ev.clientY >= r.top && ev.clientY < r.bottom;
        });
        if (!over || over.dataset.rowkey === key) return;
        const r = over.getBoundingClientRect();
        next = moveRow(next, key, over.dataset.rowkey!, ev.clientY > r.top + r.height / 2);
        setDraft(next);
      },
      () => {
        if (orderedRows(next).join() !== orderedRows(timeline).join()) commit(next);
        setDraft(null);
      },
    );
  };

  const on = (key: string) => !timeline.hidden?.includes(key);
  // The start of a lane (its drag handle), and its content: faded while the lane is off.
  const head = (key: string, hint?: string, onContextMenu?: (e: React.MouseEvent) => void) => (
    <LaneHead timeline={timeline} lane={key} hint={hint} commit={commit} onDragStart={onLabelDown} onContextMenu={onContextMenu} onDelete={() => onSelect(null)} onRemoveClips={props.onRemoveClips} />
  );
  const content = (key: string) => `relative flex-1 ${laneOff(timeline, key) ? "opacity-35" : ""}`;
  const SOUND_TONE = {
    voice: { box: "bg-emerald-500/25 text-emerald-800 dark:text-emerald-300", on: "ring-2 ring-emerald-500", off: "ring-1 ring-emerald-500/40", grip: "hover:bg-emerald-500/60" },
    loose: { box: "bg-amber-500/25 text-amber-800 dark:text-amber-300", on: "ring-2 ring-amber-500", off: "ring-1 ring-amber-500/50", grip: "hover:bg-amber-500/60" },
    song: { box: "bg-violet-500/20 text-violet-800 dark:text-violet-300", on: "ring-2 ring-violet-500", off: "ring-1 ring-violet-500/40", grip: "hover:bg-violet-500/60" },
    sound: { box: "bg-sky-500/20 text-sky-900 dark:text-sky-200", on: "ring-2 ring-sky-500", off: "ring-1 ring-sky-500/40", grip: "hover:bg-sky-500/60" },
  };
  const soundBlocks = (lane: string) =>
    sounds
      .filter((s) => soundLane(s) === lane)
      .flatMap((s): { s: PlacedSound; sentence?: number; first: boolean; last: boolean; from: number; to: number }[] => {
        const said = isVoice(s) ? sentencesOn(s) : [];
        if (!said.length) return [{ s, first: true, last: true, from: s.globalStart, to: s.globalStart + s.length }];
        const ends = partsOf(timeline, s.id);
        return said.map((sentence, i) => ({
          s, sentence, first: !i && ends[0].id === s.id, last: i === said.length - 1 && ends[ends.length - 1].id === s.id, ...sentenceSpan(s, sentence),
        }));
      })
      .map(({ s, sentence, first, last, from, to }) => {
        const selected = isPicked(s) && (sound!.sentence === undefined || sound!.sentence === sentence);
        const one = selected && sentence !== undefined && sound!.sentence === sentence;
        const c = SOUND_TONE[isSong(s) ? "song" : !isVoice(s) ? "sound" : s.link ? "voice" : "loose"];
        const over = overlapping.has(s.id);
        return (
          <div
            key={`${s.id}:${sentence ?? ""}`}
            data-sound={s.id}
            data-sentence={sentence}
            onPointerDown={(e) => onSoundDown(e, s, "move", sentence)}
            onContextMenu={(e) => {
              const one = isPicked(s) && sound!.sentence !== undefined ? sentence : undefined;
              if (!selected) onSelect({ type: "sound", id: voiceKey(s), ...(one === undefined ? {} : { sentence: one }) });
              props.onSoundMenu(e, s, one);
            }}
            title={over ? t`This voice runs into the next one` : isVoice(s) ? (s.link ? t`Drag to shift the narration` : t`Unlinked: drag it anywhere`) : undefined}
            className={`absolute top-1 bottom-1 rounded-md px-1.5 text-[10px] flex items-center gap-1 overflow-hidden cursor-grab ${one ? "bg-navi text-on-accent" : s.muted ? "bg-zinc-300/60 dark:bg-zinc-700/60 text-zinc-500" : c.box} ${over ? (selected ? "ring-[3px] ring-red-500" : "ring-2 ring-red-500") : one ? "ring-2 ring-navi" : selected ? c.on : c.off} ${selected ? "z-10" : "z-[5]"}`}
            style={{ left: from * pps, width: Math.max(6, (to - from) * pps - 1) }}
          >
            {first && isVoice(s) && !s.link && <UnlinkIcon className="w-2.5 h-2.5 shrink-0" />}
            {first && s.muted && <VolumeX className="w-3 h-3 shrink-0" />}
            <span className="truncate">{sentence === undefined ? soundTitle(s) : s.sentences![sentence].text}</span>
            {first && <div onPointerDown={(e) => onSoundDown(e, s, "start", sentence)} className={`absolute left-0 top-0 bottom-0 w-1.5 cursor-ew-resize ${c.grip}`} />}
            {last && <div onPointerDown={(e) => onSoundDown(e, s, "end", sentence)} className={`absolute right-0 top-0 bottom-0 w-1.5 cursor-ew-resize ${c.grip}`} />}
          </div>
        );
      });
  const TEXT_TONE = {
    fuchsia: { box: "top-1 bottom-1 leading-[22px] bg-fuchsia-500/15", on: "ring-2 ring-fuchsia-500", off: "ring-1 ring-fuchsia-500/30", grip: "hover:bg-fuchsia-500/60" },
    amber: { box: "top-0.5 bottom-0.5 leading-[20px] bg-amber-500/15", on: "ring-2 ring-amber-500", off: "ring-1 ring-amber-500/30", grip: "hover:bg-amber-500/60" },
  };
  const textBlock = (x: PlacedText, tone: keyof typeof TEXT_TONE) => {
    const c = TEXT_TONE[tone];
    const selected = selection?.type === "text" && selection.id === x.id;
    return (
      <div
        key={x.id}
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
        <div onPointerDown={(e) => onTextDown(e, x, "start")} className={`absolute left-0 top-0 bottom-0 w-1.5 cursor-ew-resize ${c.grip}`} />
        <div onPointerDown={(e) => onTextDown(e, x, "end")} className={`absolute right-0 top-0 bottom-0 w-1.5 cursor-ew-resize ${c.grip}`} />
      </div>
    );
  };

  return (
    <div
      ref={scroller}
      data-saves-typing
      className={`relative flex-1 min-h-0 overflow-auto custom-scrollbar select-none ${props.razor ? "[&_:is([data-clip],[data-sound],[data-overlay])]:cursor-crosshair! [&_:is([data-clip],[data-sound],[data-overlay])_*]:cursor-crosshair!" : ""}`}
      onPointerDownCapture={cutHere}
      // A press on empty space (no clip, cue or title under it) clears the selection.
      onPointerDown={(e) => {
        const el = e.target as HTMLElement;
        if (el === e.currentTarget || el === lanesRef.current || el.dataset.lane || el.dataset.row) onSelect(null);
      }}
    >
      <div ref={lanesRef} className="relative flex flex-col" style={{ width, minWidth: "100%" }}>
        <Playhead scroller={scroller} pps={pps} />

        <div className="sticky top-0 z-30 shrink-0 flex border-b border-zinc-200/70 dark:border-white/5 bg-panel cursor-pointer" style={{ height: LANE.ruler }} onPointerDown={seekFromRuler}>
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
          className="group/clips relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: LANE.video, order: row("clips").order }}
          data-rowkey="clips"
          data-row
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "video")}
          onDragOver={(e) => {
            if (e.dataTransfer.types.includes(AUDIO_DRAG)) return soundDrop().onDragOver(e);
            if (!e.dataTransfer.types.includes(MEDIA_DRAG)) return;
            e.preventDefault();
            e.dataTransfer.dropEffect = "copy";
            setMediaDrop(dropTarget(placed, timeAt(e.clientX)));
          }}
          onDragLeave={() => setMediaDrop(null)}
          onDrop={(e) => {
            const rel = e.dataTransfer.getData(MEDIA_DRAG);
            setMediaDrop(null);
            if (!rel) return soundDrop().onDrop(e);
            e.preventDefault();
            props.onMediaDrop(rel, dropTarget(placed, timeAt(e.clientX)));
          }}
        >
          {head("clips")}
          <div className={content("clips")} data-lane="video">
            {placed.map((p, i) => {
              const dragging = drag?.id === p.seg.id;
              const selected = selection?.type === "segment" && selection.id === p.seg.id;
              const pending = isPending(p.seg);
              const photo = pending ? standIn(p.seg, waypoints) : undefined;
              const guessed = p.seg.voice === "estimated";
              return (
                <div
                  key={p.seg.id}
                  data-clip={p.seg.id}
                  onPointerDown={(e) => onSegmentDown(e, i)}
                  onContextMenu={(e) => {
                    onSelect({ type: "segment", id: p.seg.id });
                    props.onSegmentMenu(e, p.seg);
                  }}
                  title={guessed ? t`The length is an estimate until the voice is ready.` : undefined}
                  className={`group/seg absolute top-1.5 bottom-1.5 rounded-lg overflow-hidden bg-zinc-200 dark:bg-zinc-800 cursor-grab active:cursor-grabbing transition-none ${
                    selected ? "ring-2 ring-navi" : guessed ? "border border-dashed border-zinc-400 dark:border-zinc-500" : "ring-1 ring-black/10 dark:ring-white/10"
                  } ${dragging ? "z-40 opacity-80 shadow-lg" : ""}`}
                  style={{
                    left: p.start * pps + 1,
                    width: Math.max(8, p.length * pps - 2),
                    transform: dragging ? `translateX(${drag!.dx}px)` : undefined,
                  }}
                >
                  {!pending && <ClipStill url={mediaUrl(projectDir, p.seg.video)} at={p.seg.trimIn + 0.1} className="absolute inset-0 w-full h-full object-cover opacity-60 pointer-events-none" />}
                  {photo && <img src={mediaUrl(projectDir, photo)} alt="" draggable={false} className="absolute inset-0 w-full h-full object-cover opacity-60 pointer-events-none" />}
                  <div className={`absolute left-0 top-0 bottom-0 w-1 ${kindColor[p.seg.kind]}`} />
                  <div className="absolute inset-x-2 top-1 flex items-center gap-1 text-[11px] font-medium text-zinc-900 dark:text-white drop-shadow-sm pointer-events-none">
                    <span className="truncate" title={p.seg.label}>{titleOf(p.seg)}</span>
                  </div>
                  <div className="absolute left-2 bottom-1 text-[10px] tabular-nums text-zinc-700 dark:text-zinc-200 pointer-events-none">{p.length.toFixed(1)}s{speedOf(p.seg) !== 1 && ` · ${speedOf(p.seg)}×`}</div>
                  {props.busyJob && isBusyClip(clipFiles(timeline, p.seg), props.busyJob) && (
                    <div className="absolute inset-0 z-10 flex items-center justify-center gap-1.5 bg-black/45 text-[11px] font-medium text-white pointer-events-none" title={t`Making this stop again...`}>
                      <Loader2 className="w-3.5 h-3.5 shrink-0 animate-spin" />
                      {p.length * pps > 110 && <span className="truncate">{t`Making this stop again...`}</span>}
                    </div>
                  )}
                  <div onPointerDown={(e) => onTrim(e, p.seg, "in")} className="absolute left-0 top-0 bottom-0 w-2 cursor-ew-resize hover:bg-navi/60" />
                  <div onPointerDown={(e) => onTrim(e, p.seg, "out")} className="absolute right-0 top-0 bottom-0 w-2 cursor-ew-resize hover:bg-navi/60" />
                </div>
              );
            })}
            {!drag &&
              placed.slice(0, -1).map((p, i) => {
                const [a, b] = [titleOf(p.seg), titleOf(placed[i + 1].seg)];
                const on = p.seg.fadeIntoNext > 0;
                if (!on && Math.min(p.length, placed[i + 1].length) * pps < 40) return null; // no room beside the edges to trim
                return (
                  <button
                    key={`join-${p.seg.id}`}
                    type="button"
                    aria-label={`${t`Transition`}: ${t`Between ${a} and ${b}`}`}
                    onPointerDown={(e) => e.stopPropagation()}
                    onClick={(e) => props.onJoinMenu(e, p.seg.id)}
                    className={`group/tool absolute z-20 top-1/2 -translate-x-1/2 -translate-y-1/2 flex h-6 w-5 items-center justify-center rounded-md bg-zinc-900 text-white shadow-sm transition-opacity dark:bg-zinc-100 dark:text-zinc-900 focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-navi ${
                      on ? "" : "opacity-0 group-hover/clips:opacity-100"
                    }`}
                    style={{ left: placed[i + 1].start * pps }}
                  >
                    <ChevronsRightLeft className="h-3.5 w-3.5" />
                    <Tip label={t`Transition`} />
                  </button>
                );
              })}
            {mediaDrop &&
              ("replace" in mediaDrop ? (
                placed
                  .filter((p) => p.seg.id === mediaDrop.replace)
                  .map((p) => (
                    <div key="media-drop" className="absolute top-1 bottom-1 z-40 flex items-center justify-center rounded-lg ring-2 ring-navi bg-navi/25 text-[11px] font-medium text-white pointer-events-none overflow-hidden" style={{ left: p.start * pps, width: p.length * pps }}>
                      {p.length * pps > 90 && t`Replace picture`}
                    </div>
                  ))
              ) : (
                <div className="absolute top-0 bottom-0 w-0.5 bg-navi z-40 pointer-events-none" style={{ left: (placed[mediaDrop.insert]?.start ?? (placed.length ? placed[placed.length - 1].start + placed[placed.length - 1].length : 0)) * pps }} />
              ))}
            {dropX !== null && <div className="absolute top-0 bottom-0 w-0.5 bg-navi z-40 pointer-events-none" style={{ left: dropX }} />}
            {!placed.length && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`No clips yet`}</div>}
          </div>
        </div>

        {on("voice") && (
        <div className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5" style={{ height: tall("voice", LANE.voice), order: row("voice").order }} data-rowkey="voice" data-row data-layer={`audio:${NARRATION_TRACK}`} {...soundDrop(NARRATION_TRACK)}>
          {head("voice", t`Right-click: every narration's sentences`, (e) => props.onLaneMenu(e, 0, "voice"))}
          <div className={content("voice")} data-lane="voice">
            {placed
              .filter((p) => p.seg.voice && !voiceOf(timeline, p.seg.id))
              .map((p) => (
                <div
                  key={p.seg.id}
                  className="absolute top-1 bottom-1 rounded-md border border-dashed border-zinc-400 dark:border-zinc-500 text-[10px] leading-[16px] px-1.5 truncate text-zinc-500 dark:text-zinc-400"
                  style={{ left: (p.start + (genOf(p.seg)[0] ?? 0)) * pps, width: Math.max(6, (p.length - (genOf(p.seg)[0] ?? 0)) * pps - 2) }}
                >
                  {voiceText(doingOf(work, p.seg).voice)}
                </div>
              ))}
            {soundBlocks("voice")}
            {volumeLines("voice")}
            {keyMarks("voice")}
          </div>
        </div>
        )}

        {overlayTracks.map((overlayRows, track) => on(`video:${track}`) && (
        <div
          key={`video:${track}`}
          className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: tall(`video:${track}`, LANE.overlay), order: row(`video:${track}`).order }}
          data-rowkey={`video:${track}`}
          data-row
          data-layer={`video:${track}`}
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "overlay", track)}
          onDragOver={(e) => {
            if (!e.dataTransfer.types.includes(MEDIA_DRAG)) return;
            e.preventDefault();
            e.dataTransfer.dropEffect = "copy";
          }}
          onDrop={(e) => {
            const rel = e.dataTransfer.getData(MEDIA_DRAG);
            if (!rel) return;
            e.preventDefault();
            props.onBrollDrop(rel, clamp(timeAt(e.clientX), 0, total), track);
          }}
        >
          {head(`video:${track}`, t`Banners, images and video over the picture`)}
          <div className={content(`video:${track}`)} data-lane="overlay">
            {overlayRows.rows.map(({ o, row }) => {
              const selected = selection?.type === "overlay" && selection.id === o.id;
              const rowH = (tall(`video:${track}`, LANE.overlay) - 6) / overlayRows.count;
              return (
                <div
                  key={o.id}
                  data-overlay={o.card ? undefined : o.id}
                  onPointerDown={(e) => onOverlayDown(e, o, "move")}
                  onContextMenu={(e) => {
                    if (o.card) return; // a walk's card has only its lane's menu
                    onSelect({ type: "overlay", id: o.id });
                    props.onOverlayMenu(e, o);
                  }}
                  className={`absolute rounded-md px-1.5 text-[11px] flex items-center overflow-hidden cursor-grab bg-teal-500/15 text-zinc-800 dark:text-zinc-100 ${o.hidden ? "opacity-40" : ""} ${selected ? "ring-2 ring-teal-500 z-10" : "ring-1 ring-teal-500/30"}`}
                  style={{ left: o.globalStart * pps, width: Math.max(6, (o.globalEnd - o.globalStart) * pps - 1), top: 3 + row * rowH, height: rowH - 1 }}
                >
                  {rowH > 12 && <span className="truncate">{o.card ? cardLabel(o.card.name) : (o.items?.[0] as { text?: string } | undefined)?.text || o.path.split("/").pop()}</span>}
                  <div onPointerDown={(e) => onOverlayDown(e, o, "start")} className="absolute left-0 top-0 bottom-0 w-1.5 cursor-ew-resize hover:bg-teal-500/60" />
                  <div onPointerDown={(e) => onOverlayDown(e, o, "end")} className="absolute right-0 top-0 bottom-0 w-1.5 cursor-ew-resize hover:bg-teal-500/60" />
                </div>
              );
            })}
            {keyMarks(`video:${track}`)}
            {!overlayRows.rows.length && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`Right-click to add a banner, text, an image or a video`}</div>}
          </div>
        </div>
        ))}

        {layersOf(timeline, "text").map((track) => on(`text:${track}`) && (
        <div
          key={`text:${track}`}
          className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: tall(`text:${track}`, LANE.text), order: row(`text:${track}`).order }}
          data-rowkey={`text:${track}`}
          data-row
          data-layer={`text:${track}`}
          onDoubleClick={(e) => {
            if (e.target === e.currentTarget || (e.target as HTMLElement).dataset.lane) props.onAddText(timeAt(e.clientX), track);
          }}
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "text", track)}
        >
          {head(`text:${track}`)}
          <div className={content(`text:${track}`)} data-lane="text">
            {texts.filter((x) => (x.track ?? 0) === track).map((x) => textBlock(x, "fuchsia"))}
            {keyMarks(`text:${track}`)}

            {!texts.some((x) => (x.track ?? 0) === track) && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`Double-click to add a title`}</div>}
          </div>
        </div>
        ))}

        {on("credit") && (
        <div className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5" style={{ height: tall("credit", LANE.credit), order: row("credit").order }} data-rowkey="credit" data-row>
          {head("credit")}
          <div className={content("credit")} data-lane="credit">
            {credits.map((x) => textBlock(x, "amber"))}
            {keyMarks("credit")}
            {!credits.length && (
              <div className="absolute inset-0 flex items-center px-3 text-[11px] text-zinc-400 pointer-events-none">
                {t`Photo credits typed in the stop editor appear here`}
              </div>
            )}
          </div>
        </div>
        )}

        {layersOf(timeline, "subtitle").map((track) => on(`subtitle:${track}`) && (
        <div
          key={`subtitle:${track}`}
          className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: LANE.subtitle, order: row(`subtitle:${track}`).order }}
          data-rowkey={`subtitle:${track}`}
          data-row
          data-layer={`subtitle:${track}`}
          onDoubleClick={(e) => {
            if (e.target === e.currentTarget || (e.target as HTMLElement).dataset.lane) addCueAt(timeAt(e.clientX), track);
          }}
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "subtitle", track)}
        >
          {head(`subtitle:${track}`)}
          <div className={content(`subtitle:${track}`)} data-lane="subtitle" onPointerDown={onCueLaneDown}>
            {marquee && <div className="absolute top-0 bottom-0 bg-navi/10 border border-navi/50 rounded-sm pointer-events-none" style={{ left: marquee.a * pps, width: (marquee.b - marquee.a) * pps }} />}
            {cues.filter((c) => (c.track ?? 0) === track).map((c) => {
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
                    selected ? "ring-2 ring-navi" : guessedVoices.has(c.segmentId!) ? "border border-dashed border-navi/50" : "ring-1 ring-navi/30"
                  }`}
                  style={{ left: c.globalStart * pps, width: Math.max(6, (c.globalEnd - c.globalStart) * pps - 1) }}
                >
                  {c.style && <span title={t`Has its own style`} className="inline-block w-1.5 h-1.5 mr-1 mb-px rounded-full bg-amber-500 align-middle" />}
                  {!c.voice && speakingAt(voices, (c.globalStart + c.globalEnd) / 2) && <UnlinkIcon className="inline w-2.5 h-2.5 mr-1 -mt-px" />}
                  {c.text}
                  <div onPointerDown={(e) => onCueDown(e, c, "start")} className="absolute left-0 top-0 bottom-0 w-1.5 cursor-ew-resize hover:bg-navi/60" />
                  <div onPointerDown={(e) => onCueDown(e, c, "end")} className="absolute right-0 top-0 bottom-0 w-1.5 cursor-ew-resize hover:bg-navi/60" />
                </div>
              );
            })}
            {!cues.some((c) => (c.track ?? 0) === track) && <div className="absolute inset-0 flex items-center px-3 text-[12px] text-zinc-400 pointer-events-none">{t`Double-click to add a subtitle`}</div>}
          </div>
        </div>
        ))}

        {on("music") && (
        <div
          className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5"
          style={{ height: tall("music", LANE.music), order: row("music").order }}
          data-rowkey="music"
          data-row
          onContextMenu={(e) => props.onLaneMenu(e, timeAt(e.clientX), "music")}
          onDragOver={(e) => {
            if (!e.dataTransfer.types.includes(AUDIO_DRAG)) return;
            e.preventDefault();
            e.dataTransfer.dropEffect = "copy";
          }}
          onDrop={(e) => {
            const rel = e.dataTransfer.getData(AUDIO_DRAG);
            if (!rel) return;
            e.preventDefault();
            props.onMusicDrop(rel, clamp(timeAt(e.clientX), 0, total));
          }}
        >
          {head("music")}
          <div className={content("music")} data-lane="music">
            {soundBlocks("music")}
            {volumeLines("music")}
            {keyMarks("music")}
          </div>
        </div>
        )}

        {layersOf(timeline, "audio").map((layer) => (
          <div key={`audio:${layer}`} className="relative shrink-0 flex border-b border-zinc-200/70 dark:border-white/5" style={{ height: tall(`audio:${layer}`, SOUND_LANE), order: row(`audio:${layer}`).order }} data-rowkey={`audio:${layer}`} data-row data-layer={`audio:${layer}`} {...soundDrop(layer)}>
            {head(`audio:${layer}`)}
            <div className={content(`audio:${layer}`)} data-lane="sound">
              {soundBlocks(`audio:${layer}`)}
              {volumeLines(`audio:${layer}`)}
              {keyMarks(`audio:${layer}`)}
              {!sounds.some((s) => s.track === layer) && (
                <div className="absolute inset-0 flex items-center px-3 text-[11px] text-zinc-400 pointer-events-none">{t`Drag audio here from the media panel`}</div>
              )}
            </div>
          </div>
        ))}

        <div className="relative shrink-0 flex" style={{ height: LANE.addLayer, order: ADD_ROW }} data-row {...soundDrop(layerCount(timeline, "audio"))}>
          <div className={laneLabel} style={{ width: LABEL_W }} />
          <button
            type="button"
            onClick={props.onAddLayer}
            style={{ left: LABEL_W }}
            className="sticky flex items-center gap-1.5 self-center h-6 px-2 rounded-md text-[11px] text-zinc-500 dark:text-zinc-400 hover:bg-zinc-200/60 dark:hover:bg-white/5 transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            {t`Add layer`}
          </button>
        </div>
      </div>
    </div>
  );
}
