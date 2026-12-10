import { t } from "@lingui/core/macro";
import { movePoint, Shape } from "./shapes";

const KEYS: Record<string, [number, number]> = { ArrowLeft: [-0.01, 0], ArrowRight: [0.01, 0], ArrowUp: [0, -0.01], ArrowDown: [0, 0.01] };

/** A draggable dot on each corner of a polygon. The parent must stop `.shape-handle` from dragging the box. */
export function ShapeHandles({ shape, w, h, onPreview, onCommit }: { shape: Shape; w: number; h: number; onPreview: (s: Shape | null) => void; onCommit: (s: Shape) => void }) {
  if (shape.kind !== "polygon") return null;
  const dragged = (e: React.PointerEvent<HTMLButtonElement>, at: number) => {
    const box = e.currentTarget.parentElement!.getBoundingClientRect();
    return movePoint(shape, at, (e.clientX - box.left) / w, (e.clientY - box.top) / h);
  };
  return (
    <>
      {shape.points.map(([x, y], at) => {
        const number = at + 1;
        return (
          <button key={at} type="button" aria-label={t`Corner ${number}`}
            className="shape-handle absolute z-10 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-navi bg-white cursor-move touch-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-navi"
            style={{ left: x * w, top: y * h }}
            onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
            onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) onPreview(dragged(e, at)); }}
            onPointerUp={(e) => { if (!e.currentTarget.hasPointerCapture(e.pointerId)) return; onCommit(dragged(e, at)); onPreview(null); }}
            onPointerCancel={() => onPreview(null)}
            onKeyDown={(e) => {
              const step = KEYS[e.key];
              if (!step) return;
              e.preventDefault();
              onCommit(movePoint(shape, at, x + step[0], y + step[1]));
            }}
          />
        );
      })}
    </>
  );
}
