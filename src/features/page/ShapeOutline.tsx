import { useId } from "react";
import { Paint } from "./paint";
import { outline, Shape } from "./shapes";

/** A box's shape and paint drawn over it, in the current text color where the paint says nothing.
 *  `dimOutside` shades what the shape cuts off. `scale`: board px per px of a 1080-high frame. */
export function ShapeOutline({ shape, paint, w, h, scale = 1, dimOutside = false }: { shape?: Shape; paint?: Paint; w: number; h: number; scale?: number; dimOutside?: boolean }) {
  const id = useId().replace(/:/g, "");
  const points = outline(shape, w, h).map((p) => p.join(",")).join(" ");
  const { fill, stroke, tint, shadow } = paint ?? {};
  const a = ((fill?.angle ?? 0) * Math.PI) / 180;
  // the same gradient line as CSS and the video's, in px
  const half = (w * Math.abs(Math.cos(a)) + h * Math.abs(Math.sin(a))) / 2;
  const reach = tint?.from === "left" || tint?.from === "right" ? w * tint.size : h * (tint?.size ?? 0);
  const ends = { bottom: [0, h, 0, h - reach], top: [0, 0, 0, reach], left: [0, 0, reach, 0], right: [w, 0, w - reach, 0] }[tint?.from ?? "bottom"];
  return (
    <svg width={w} height={h} className="absolute left-0 top-0 pointer-events-none overflow-visible" aria-hidden style={shadow ? { filter: "drop-shadow(0 3px 6px rgb(0 0 0 / 0.45))" } : undefined}>
      <defs>
        <clipPath id={`${id}clip`}><polygon points={points} /></clipPath>
        {fill?.color2 && (
          <linearGradient id={`${id}fill`} gradientUnits="userSpaceOnUse" x1={w / 2 - half * Math.cos(a)} y1={h / 2 - half * Math.sin(a)} x2={w / 2 + half * Math.cos(a)} y2={h / 2 + half * Math.sin(a)}>
            <stop offset="0" stopColor={fill.color} /><stop offset="1" stopColor={fill.color2} />
          </linearGradient>
        )}
        {tint && (
          <linearGradient id={`${id}tint`} gradientUnits="userSpaceOnUse" x1={ends[0]} y1={ends[1]} x2={ends[2]} y2={ends[3]}>
            <stop offset="0" stopColor={tint.color} stopOpacity={tint.strength} /><stop offset="1" stopColor={tint.color} stopOpacity={0} />
          </linearGradient>
        )}
      </defs>
      {dimOutside && <path d={`M0 0H${w}V${h}H0Z M${points}Z`} fillRule="evenodd" className="fill-zinc-900/30 dark:fill-black/50" />}
      <polygon points={points} fill={fill ? (fill.color2 ? `url(#${id}fill)` : fill.color) : "currentColor"} fillOpacity={fill ? 1 : dimOutside ? 0 : 0.18} />
      {tint && reach > 0 && <polygon points={points} fill={`url(#${id}tint)`} />}
      {/* twice as wide and clipped: only the inner half shows, as in the video */}
      <polygon points={points} fill="none" clipPath={`url(#${id}clip)`} stroke={stroke ? stroke.color : "currentColor"} strokeWidth={stroke ? stroke.width * scale * 2 : 4} />
    </svg>
  );
}
