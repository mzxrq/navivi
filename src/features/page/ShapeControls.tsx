import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Slider } from "../../components/ui/Slider";
import { Tip } from "../../components/ui/Tip";
import { outline, presetOf, presetShape, regularPolygon, Shape, ShapePreset, slanted, slantOf } from "./shapes";

const PRESETS: ShapePreset[] = ["rect", "rounded", "ellipse", "polygon", "slant"];
const presetName = (p: ShapePreset) => ({ rect: t`Rectangle`, rounded: t`Rounded`, ellipse: t`Circle`, polygon: t`Polygon`, slant: t`Slanted` })[p];

/** Picks a section's or banner's shape and tunes it; each pick or slider release is one change. */
export function ShapeControls({ shape, onChange }: { shape: Shape | undefined; onChange: (s: Shape | undefined) => void }) {
  const current = presetOf(shape);
  const polygon = shape?.kind === "polygon" ? shape : null;
  const roundness = polygon?.round ?? 0;
  const slant = slantOf(shape); // also 0 for the plain box, so the slider stays while dragged through 0
  const row = (label: string, value: number, min: number, max: number, step: number, apply: (v: number) => Shape) => (
    <div>
      <p className="text-[11px] text-zinc-500">{label}</p>
      <Slider label={label} value={value} min={min} max={max} step={step} onCommit={(v) => onChange(apply(v))} />
    </div>
  );
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-zinc-500"><Trans>Shape</Trans></p>
      <div className="flex gap-1">
        {PRESETS.map((p) => (
          <button key={p} type="button" aria-label={presetName(p)} aria-pressed={current === p} onClick={() => onChange(presetShape(p))}
            className={`group/tool relative size-8 flex items-center justify-center rounded-lg transition-colors ${current === p ? "bg-navi/10 text-navi" : "text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5"}`}>
            <svg width="18" height="14" viewBox="-1 -1 18 14" aria-hidden>
              <polygon points={outline(presetShape(p), 16, 12).map((point) => point.join(",")).join(" ")} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
            </svg>
            <Tip label={presetName(p)} />
          </button>
        ))}
      </div>
      {polygon && current !== "slant" && row(t`Roundness`, roundness, 0, 0.5, 0.01, (v) => ({ ...polygon, round: v }))}
      {current === "polygon" && polygon && row(t`Corners`, polygon.points.length, 3, 8, 1, (v) => ({ ...(regularPolygon(v) as typeof polygon), round: roundness }))}
      {slant !== null && row(t`Slant`, slant, -0.4, 0.4, 0.01, slanted)}
    </div>
  );
}
