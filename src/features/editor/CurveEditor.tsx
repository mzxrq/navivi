// The speed between two keyframes, drawn by hand: time goes right, the change goes up.
import { useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { focusRing } from "../../components/ui/frame";

export type Curve = [number, number, number, number];
const STEP = 0.05;
const OVER = 0.5; // how far past the start and the end a handle may pull
const tidy = (v: number, min: number, max: number) => +Math.min(max, Math.max(min, v)).toFixed(3);

export function CurveEditor({ curve, onChange }: { curve: Curve; onChange: (curve: Curve) => void }) {
  const svg = useRef<SVGSVGElement>(null);
  const [live, setLive] = useState<Curve | null>(null);
  const shown = live ?? curve;
  const y = (v: number) => 100 - v * 100;
  const moved = (i: 0 | 2, px: number, py: number): Curve => {
    const next: Curve = [...shown];
    next[i] = tidy(px, 0, 1);
    next[i + 1] = tidy(py, -OVER, 1 + OVER);
    return next;
  };
  const drag = (i: 0 | 2) => (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    e.stopPropagation();
    let last: Curve | null = null;
    const move = (ev: PointerEvent) => {
      const at = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.current!.getScreenCTM()!.inverse());
      setLive((last = moved(i, at.x / 100, 1 - at.y / 100)));
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setLive(null);
      if (last) onChange(last);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  const keys = (i: 0 | 2) => (e: React.KeyboardEvent) => {
    const by = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, STEP], ArrowDown: [0, -STEP] }[e.key];
    if (!by) return;
    e.preventDefault();
    e.stopPropagation(); // the arrows also move the playhead
    onChange(moved(i, shown[i] + by[0], shown[i + 1] + by[1]));
  };
  const [x1, y1, x2, y2] = shown;
  return (
    <svg ref={svg} viewBox="-8 -58 116 216" className="h-52 w-full touch-none rounded-xl bg-raised">
      <path d="M0 0H100V100H0Z" className="fill-none stroke-zinc-400/50" strokeWidth={1} />
      <path d={`M0 100C${x1 * 100} ${y(y1)} ${x2 * 100} ${y(y2)} 100 0`} className="fill-none stroke-navi" strokeWidth={3} strokeLinecap="round" />
      {([0, 2] as const).map((i) => (
        <g key={i}>
          <path d={`M${i ? "100 0" : "0 100"}L${shown[i] * 100} ${y(shown[i + 1])}`} className="stroke-zinc-500 dark:stroke-zinc-400" strokeWidth={1.5} />
          <circle
            cx={shown[i] * 100}
            cy={y(shown[i + 1])}
            r={6}
            role="slider"
            tabIndex={0}
            aria-label={i ? t`End of the curve` : t`Start of the curve`}
            aria-valuemin={0}
            aria-valuemax={1}
            aria-valuenow={shown[i]}
            aria-valuetext={`${shown[i]}, ${shown[i + 1]}`}
            onPointerDown={drag(i)}
            onKeyDown={keys(i)}
            className={`cursor-grab fill-white stroke-navi ${focusRing}`}
            strokeWidth={2.5}
          />
        </g>
      ))}
    </svg>
  );
}
