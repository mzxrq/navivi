// Moving, sizing and turning the selected thing on the preview, and the way it goes between its keyframes.
import { useRef } from "react";
import { t } from "@lingui/core/macro";
import type { Keyed } from "./keyed";

/** Where a thing is on the frame, in px of 1920 x 1080: the point it is sized and turned about, and its box from there. */
export interface Placed {
  x: number;
  y: number;
  left: number;
  top: number;
  width: number;
  height: number;
  rotation: number;
}
/** What a gesture changes: `size` is how many times as large. */
export type Change = { position: [number, number] } | { size: number } | { rotation: number };

const SMALLEST = 24;
const CORNERS = { nw: [0, 0, "nwse"], ne: [1, 0, "nesw"], sw: [0, 1, "nesw"], se: [1, 1, "nwse"] } as const;

interface HandlesProps {
  at: Placed;
  k: number; // px on the screen per px of the video
  onLive: (change: Change | null) => void;
  onDone: (change: Change) => void;
  children?: React.ReactNode;
}

export function Handles({ at, k, onLive, onDone, children }: HandlesProps) {
  const zero = useRef<HTMLDivElement>(null);
  const grab = (e: React.PointerEvent, change: (from: PointerEvent | React.PointerEvent, to: PointerEvent, middle: { x: number; y: number }) => Change) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const frame = zero.current!.parentElement!.getBoundingClientRect();
    const middle = { x: frame.left + at.x * k, y: frame.top + at.y * k };
    const from = { clientX: e.clientX, clientY: e.clientY } as PointerEvent;
    let last: Change | null = null;
    const move = (ev: PointerEvent) => {
      if (!last && Math.hypot(ev.clientX - from.clientX, ev.clientY - from.clientY) < 2) return;
      onLive((last = change(from, ev, middle)));
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      onLive(null);
      if (last) onDone(last);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  };
  const angle = (ev: { clientX: number; clientY: number }, m: { x: number; y: number }) => (Math.atan2(ev.clientY - m.y, ev.clientX - m.x) * 180) / Math.PI;
  const far = (ev: { clientX: number; clientY: number }, m: { x: number; y: number }) => Math.hypot(ev.clientX - m.x, ev.clientY - m.y);

  return (
    <div ref={zero} className="absolute w-0 h-0" style={{ left: at.x * k, top: at.y * k, transform: at.rotation ? `rotate(${at.rotation}deg)` : undefined }}>
      <div
        data-handles
        onPointerDown={(e) => grab(e, (a, b) => ({ position: [Math.round(at.x + (b.clientX - a.clientX) / k), Math.round(at.y + (b.clientY - a.clientY) / k)] }))}
        className="absolute ring-2 ring-navi cursor-move pointer-events-auto touch-none"
        style={{ left: at.left * k, top: at.top * k, width: at.width * k, height: at.height * k }}
      >
        {children}
        {Object.entries(CORNERS).map(([name, [x, y, cursor]]) => (
          <div
            key={name}
            data-corner={name}
            onPointerDown={(e) => grab(e, (a, b, m) => ({ size: Math.max(SMALLEST / at.width, far(b, m) / Math.max(1, far(a, m))) }))}
            className="absolute w-3 h-3 -translate-x-1/2 -translate-y-1/2 rounded-sm bg-white ring-2 ring-navi"
            style={{ left: `${x * 100}%`, top: `${y * 100}%`, cursor: `${cursor}-resize` }}
          />
        ))}
        <span className="absolute left-1/2 -top-6 h-6 w-0.5 -translate-x-1/2 bg-navi pointer-events-none" />
        <button
          type="button"
          tabIndex={-1} // the Keyframes panel has it as a number
          aria-label={t`Rotation`}
          onPointerDown={(e) =>
            grab(e, (a, b, m) => {
              const turned = at.rotation + angle(b, m) - angle(a, m);
              const deg = Math.round(b.shiftKey ? Math.round(turned / 15) * 15 : turned);
              return { rotation: ((((deg + 180) % 360) + 360) % 360) - 180 };
            })
          }
          className="absolute left-1/2 -top-8 w-4 h-4 -translate-x-1/2 rounded-full bg-white ring-2 ring-navi cursor-grab touch-none"
        />
      </div>
    </div>
  );
}

/** A dotted line where it goes, with a diamond at each keyframe; with two position keyframes or more. */
export function KeyPath({ keyed }: { keyed: Keyed }) {
  const list = keyed.keys.position ?? [];
  if (list.length < 2) return null;
  const from = keyed.from - keyed.local(keyed.from);
  const [first, last] = [list[0].t, list[list.length - 1].t];
  const at = (seconds: number) => keyed.value("position", from + seconds).map((v) => v.toFixed(0)).join(" ");
  const line = Array.from({ length: 61 }, (_, i) => `${i ? "L" : "M"}${at(first + ((last - first) * i) / 60)}`).join("");
  return (
    <svg data-path viewBox="0 0 1920 1080" className="absolute inset-0 w-full h-full pointer-events-none text-navi" fill="none" stroke="currentColor" strokeWidth={5} aria-hidden>
      <path d={line} strokeDasharray="2 16" strokeLinecap="round" />
      {list.map((k) => (
        <path key={k.t} d={`M${at(k.t)}m0 -18l18 18l-18 18l-18 -18z`} fill="white" />
      ))}
    </svg>
  );
}
