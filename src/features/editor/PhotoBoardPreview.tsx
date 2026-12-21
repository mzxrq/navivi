import { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import boardSource from "../../../src-tauri/src-python/assets/photoboard/board.js?raw";
import type { Board, BoardSpec } from "./photoBoard";

type Built = { timeline: gsap.core.Timeline; duration: number };
type BoardApi = { build: (root: HTMLElement, spec: unknown, gsap: unknown) => Built };

// board.js is the render's own script; it sets globalThis.NaviviBoard once.
function boardApi(): BoardApi {
  const g = globalThis as { NaviviBoard?: BoardApi };
  if (!g.NaviviBoard) new Function(boardSource)();
  return g.NaviviBoard!;
}

/** The outro board at the panel's width, paused at `time` seconds into the clip. */
export function PhotoBoardPreview({ spec, layers, time }: { spec: BoardSpec; layers: Board; time: number }) {
  const frame = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const built = useRef<Built | null>(null);
  const clock = useRef(time);
  const [width, setWidth] = useState(0);
  clock.current = time;

  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    setWidth(el.clientWidth);
    if (typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => setWidth(el.clientWidth));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  // A setting change makes new layers, which rebuilds the board; no sidecar call.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const b = boardApi().build(el, { ...spec, layers }, gsap);
    b.timeline.seek(clock.current, false);
    built.current = b;
    return () => {
      b.timeline.kill();
      built.current = null;
      el.replaceChildren();
    };
  }, [spec, layers]);

  useEffect(() => { built.current?.timeline.seek(time, false); }, [time]);

  const [w, h] = spec.size;
  const scale = width / w;
  return (
    <div ref={frame} className="w-full overflow-hidden rounded-lg border border-zinc-200 dark:border-white/10" style={{ height: h * scale }}>
      <div ref={root} style={{ width: w, height: h, transform: `scale(${scale})`, transformOrigin: "top left" }} />
    </div>
  );
}
