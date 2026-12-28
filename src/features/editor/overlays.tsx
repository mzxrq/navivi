// Banners, text and images laid over the video by hand (model.Overlay): making them, and dragging them on the preview.
import { useEffect, useMemo, useRef, useState } from "react";
import { open as dialogOpen } from "@tauri-apps/plugin-dialog";
import { t } from "@lingui/core/macro";
import { call } from "../../services/backend";
import { callSidecar } from "../../services/sidecar";
import { toRelativeProjectPath } from "../../services/fileSystem";
import { newItem, snapBox, type Item } from "../page/pageModel";
import { cardStateAt, cardTrace, type Trace } from "./cards";
import { type Change, Handles, KeyPath } from "./Handles";
import { type Keyed, type KeyedPatch, keyedOf, overlayLook, patchKeyed, setValue } from "./keyed";
import { type Footage, layout, MIN_CUE, newId, Overlay, placedOverlays, type PlacedOverlay, segmentAt, TimelineData } from "./model";
import { mediaUrl, usePlayerTime, usePlaying } from "./player";
import type { Selection } from "./TimelinePane";

const FRAME = { w: 1920, h: 1080 };
const SAFE = { x: 0.05, y: 0.05, w: 0.9, h: 0.9 };

export type OverlayKind = Overlay["kind"];
type Picture = Pick<Overlay, "path" | "width" | "height" | "items" | "trimIn" | "videoDuration"> & Partial<Pick<Overlay, "x" | "y">>;

/** A video already in the project as an overlay: over the whole frame (B-roll) or in a corner (picture-in-picture). */
export async function videoOverlay(dir: string, footage: Footage, fill: boolean): Promise<Picture> {
  const size = await new Promise<{ width: number; height: number }>((resolve, reject) => {
    const video = document.createElement("video");
    const done = () => {
      const { videoWidth: width, videoHeight: height } = video;
      video.removeAttribute("src");
      video.load();
      if (width && height) resolve({ width, height });
      else reject(new Error(footage.rel));
    };
    video.preload = "metadata";
    video.onloadedmetadata = done;
    video.onerror = done;
    video.src = mediaUrl(dir, footage.rel);
  });
  const scale = fill ? Math.min(FRAME.w / size.width, FRAME.h / size.height) : 640 / Math.max(size.width, size.height);
  const width = Math.round(size.width * scale);
  const height = Math.round(size.height * scale);
  return {
    path: footage.rel,
    width,
    height,
    trimIn: 0,
    videoDuration: footage.duration,
    ...(fill ? { x: Math.round((FRAME.w - width) / 2), y: Math.round((FRAME.h - height) / 2) } : {}),
  };
}

/** A banner's or text's items drawn to a PNG in the project. */
export async function drawOverlay(dir: string, kind: OverlayKind, items: Item[]): Promise<Picture> {
  const reply = await callSidecar<{ path: string; width: number; height: number }>("layout_preview", {
    job_config: `${dir}/job_config.json`,
    overlay: { kind, items },
  });
  if (!reply.success) throw new Error(reply.error);
  return { path: reply.path, width: reply.width, height: reply.height, items };
}

const naturalSize = (url: string) =>
  new Promise<{ width: number; height: number }>((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth, height: img.naturalHeight });
    img.onerror = () => reject(new Error(url));
    img.src = url;
  });

/** The picture for a new overlay; null when the file dialog was closed. */
export async function makeOverlay(dir: string, kind: Exclude<OverlayKind, "video">): Promise<Picture | null> {
  if (kind === "image") {
    const file = await dialogOpen({ multiple: false, filters: [{ name: t`Image`, extensions: ["png", "jpg", "jpeg", "webp"] }] });
    if (!file || Array.isArray(file)) return null;
    const copied = await call("copy_asset_file", { sourcePath: file, targetDir: `${dir}/assets/image/overlays` });
    const path = toRelativeProjectPath(copied, dir);
    const size = await naturalSize(mediaUrl(dir, path));
    const scale = Math.min(1, 640 / Math.max(size.width, size.height));
    return { path, width: Math.round(size.width * scale), height: Math.round(size.height * scale) };
  }
  const item = { ...newItem("text", 4), text: kind === "banner" ? t`Caution` : t`Text`, w: 0.9 };
  return drawOverlay(dir, kind, [kind === "text" ? { ...item, style: { color: "#FFFFFF" } } : item]);
}

/** `timeline` with the picture on it from `time`: for 4 seconds (a video: all of it), top right unless it has a place
 * of its own; null with no clip to put it on. */
export function addOverlay(timeline: TimelineData, time: number, kind: OverlayKind, picture: Picture, track = 0) {
  const p = segmentAt(layout(timeline).placed, time);
  if (!p) return null;
  const start = +Math.min(Math.max(0, time - p.start), Math.max(0, p.length - MIN_CUE)).toFixed(3);
  const overlay: Overlay = {
    id: newId(),
    segmentId: p.seg.id,
    start,
    end: start + (picture.videoDuration ?? 4),
    kind,
    ...(track ? { track } : {}),
    x: Math.round(FRAME.w * (SAFE.x + SAFE.w)) - picture.width,
    y: Math.round(FRAME.h * SAFE.y),
    ...picture,
  };
  return { timeline: { ...timeline, overlays: [...(timeline.overlays ?? []), overlay] }, overlay, at: p.start + start };
}

export const patchOverlay = (timeline: TimelineData, id: string, patch: Partial<Overlay>): TimelineData => ({
  ...timeline,
  overlays: (timeline.overlays ?? []).map((o) => (o.id === id ? { ...o, ...patch } : o)),
});

export const removeOverlay = (timeline: TimelineData, id: string): TimelineData => ({
  ...timeline,
  overlays: (timeline.overlays ?? []).filter((o) => o.id !== id),
});

/** The overlay one layer up (or down): later in the list is drawn on top. */
export function reorderOverlay(timeline: TimelineData, id: string, by: 1 | -1): TimelineData {
  const overlays = [...(timeline.overlays ?? [])];
  const i = overlays.findIndex((o) => o.id === id);
  const j = i + by;
  if (i < 0 || j < 0 || j >= overlays.length) return timeline;
  [overlays[i], overlays[j]] = [overlays[j], overlays[i]];
  return { ...timeline, overlays };
}

/** Where the middle of a dragged overlay lands: on the frame's edges, the safe area's or the middle when it is let go near them. */
function dropped({ width, height }: { width: number; height: number }, [cx, cy]: [number, number]): [number, number] {
  const w = width / FRAME.w;
  const h = height / FRAME.h;
  const box = snapBox({ x: cx / FRAME.w - w / 2, y: cy / FRAME.h - h / 2, w, h }, [SAFE, { x: (1 - w) / 2, y: (1 - h) / 2, w, h }]);
  return [Math.round((box.x + w / 2) * FRAME.w), Math.round((box.y + h / 2) * FRAME.h)];
}

/** What a gesture on the preview changes, at the playhead. */
export function gestured(k: Keyed, change: Change, time: number): KeyedPatch {
  if ("position" in change) return setValue(k, "position", change.position, time);
  if ("size" in change) return setValue(k, "size", [+(k.value("size", time)[0] * change.size).toFixed(3)], time);
  return setValue(k, "rotation", [change.rotation], time);
}

/** An overlay's video, kept on the playhead by the same rule as the main one (Preview.sync). Muted, as in the export. */
function OverlayVideo({ o, src, className, style, onPointerDown }: { o: PlacedOverlay; src: string; className: string; style: React.CSSProperties; onPointerDown?: () => void }) {
  const ref = useRef<HTMLVideoElement>(null);
  const time = usePlayerTime();
  const playing = usePlaying();
  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const want = (o.trimIn ?? 0) + Math.max(0, time - o.globalStart);
    if (Math.abs(video.currentTime - want) > (playing ? 0.35 : 0.03)) video.currentTime = want;
    if (!playing) video.pause();
    else if (video.paused) video.play().catch(() => undefined);
  }, [time, playing, o.trimIn, o.globalStart]);
  return <video ref={ref} src={src} muted playsInline preload="auto" onPointerDown={onPointerDown} className={className} style={style} />;
}

interface LayerProps {
  timeline: TimelineData;
  projectDir: string;
  selection: Selection;
  onSelect: (s: Selection) => void;
  commit: (t: TimelineData) => void;
  // A card dragged, resized or hidden: the editor asks whether that goes for every leg.
  onCardEdit?: (id: string, patch: Partial<Overlay>) => void;
}

/** The overlays on the preview. Paused, one can be clicked, and the selected one dragged and resized. */
export function OverlayLayer({ timeline, projectDir, selection, onSelect, commit, onCardEdit }: LayerProps) {
  const time = usePlayerTime();
  const playing = usePlaying();
  const frame = useRef<HTMLDivElement>(null);
  const [k, setK] = useState(0);
  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const measure = () => setK(el.clientHeight / FRAME.h);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  const placed = useMemo(() => placedOverlays(timeline, layout(timeline).placed), [timeline]);
  const [traces, setTraces] = useState<Record<string, Trace>>({});
  const wanted = [...new Set(placed.flatMap((o) => (o.card?.trace ? [o.card.trace] : [])))].join("|");
  useEffect(() => {
    for (const path of wanted ? wanted.split("|") : []) cardTrace(path).then((tr) => setTraces((m) => (m[path] === tr ? m : { ...m, [path]: tr })), () => undefined);
  }, [wanted]);
  // A card shows the picture its leg's trace has at the playhead.
  const pictureOf = (o: PlacedOverlay, at: number) => {
    const tr = o.card && traces[o.card.trace];
    return tr ? cardStateAt(o.card!, tr, o.card!.clipStart + (at - o.globalStart) * (o.card!.speed || 1)) || o.path : o.path;
  };
  const picked = !playing && selection?.type === "overlay" ? keyedOf(timeline, selection) : null;
  const [live, setLive] = useState<Change | null>(null);
  const done = (keyed: Keyed, change: Change) => {
    const patch = gestured(keyed, change, time);
    if ((keyed.item as Overlay).card && onCardEdit) onCardEdit(keyed.id, patch);
    else commit(patchKeyed(timeline, keyed, patch));
  };
  return (
    <div ref={frame} className="absolute inset-0 pointer-events-none">
      {k > 0 &&
        placed.map((o) => {
          if (time < o.globalStart || time >= o.globalEnd) return null;
          const src = mediaUrl(projectDir, pictureOf(o, time));
          const at = time - o.globalStart;
          if (picked?.id === o.id) {
            // Where its keyframes put it, whatever coming in or going out is doing, so it can be grabbed.
            const look = overlayLook({ ...o, animIn: undefined, animOut: undefined, ...(live ? gestured(picked, live, time) : {}) }, at, o.globalEnd - o.globalStart);
            const { width, height } = look;
            const className = "w-full h-full max-w-none select-none pointer-events-none";
            return (
              <Handles
                key={o.id}
                at={{ x: look.cx, y: look.cy, left: -width / 2, top: -height / 2, width, height, rotation: look.rotation }}
                k={k}
                onLive={setLive}
                onDone={(change) => done(picked, "position" in change ? { position: dropped(look, change.position) } : change)}
              >
                {o.kind === "video" ? <OverlayVideo o={o} src={src} className={className} style={{ opacity: look.opacity }} /> : <img src={src} alt="" draggable={false} className={className} style={{ opacity: look.opacity }} />}
              </Handles>
            );
          }
          const look = overlayLook(o, at, o.globalEnd - o.globalStart);
          const select = () => void (!playing && onSelect({ type: "overlay", id: o.id }));
          const className = `absolute max-w-none select-none ${playing ? "" : "pointer-events-auto cursor-pointer"}`;
          const style = {
            left: (look.cx - look.width / 2) * k, top: (look.cy - look.height / 2) * k, width: look.width * k, height: look.height * k, opacity: look.opacity,
            transform: look.rotation ? `rotate(${look.rotation}deg)` : undefined,
          };
          return o.kind === "video" ? (
            <OverlayVideo key={o.id} o={o} src={src} onPointerDown={select} className={className} style={style} />
          ) : (
            <img key={o.id} src={src} alt="" draggable={false} onPointerDown={select} className={className} style={style} />
          );
        })}
      {k > 0 && picked && <KeyPath keyed={picked} />}
    </div>
  );
}
