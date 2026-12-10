import { outline, Shape } from "./shapes";

/** A box's shape drawn over it in the current text color. `dimOutside` shades what the shape cuts off. */
export function ShapeOutline({ shape, w, h, dimOutside = false }: { shape: Shape; w: number; h: number; dimOutside?: boolean }) {
  const points = outline(shape, w, h).map((p) => p.join(",")).join(" ");
  return (
    <svg width={w} height={h} className="absolute left-0 top-0 pointer-events-none overflow-visible" aria-hidden>
      {dimOutside && <path d={`M0 0H${w}V${h}H0Z M${points}Z`} fillRule="evenodd" className="fill-zinc-900/30 dark:fill-black/50" />}
      <polygon points={points} fill="currentColor" fillOpacity={dimOutside ? 0 : 0.18} stroke="currentColor" strokeWidth={2} />
    </svg>
  );
}
