import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ColorPicker } from "../../components/ui/ColorPicker";
import { Select } from "../../components/ui/Select";
import { Slider } from "../../components/ui/Slider";
import { Switch } from "../../components/ui/Switch";
import { Edge, Fill, Paint, patchPaint } from "./paint";

const percent = (v: number) => `${Math.round(v * 100)}%`;

function Toggle({ label, on, onChange, children }: { label: string; on: boolean; onChange: (on: boolean) => void; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12px] text-zinc-800 dark:text-zinc-200">{label}</span>
        <Switch checked={on} onChange={onChange} label={label} />
      </div>
      {on && children}
    </div>
  );
}

function Row({ label, value, max, step, format, onCommit }: { label: string; value: number; max: number; step: number; format?: (v: number) => string; onCommit: (v: number) => void }) {
  return (
    <div>
      <p className="text-[11px] text-zinc-500">{label}</p>
      <Slider label={label} value={value} min={0} max={max} step={step} format={format} onCommit={onCommit} />
    </div>
  );
}

/** One color, or two and an angle. */
export function FillControls({ label, fill, fallback, onChange }: { label: string; fill: Fill | undefined; fallback: string; onChange: (f: Fill | undefined) => void }) {
  return (
    <Toggle label={label} on={!!fill} onChange={(on) => onChange(on ? { color: fallback } : undefined)}>
      {fill && (
        <>
          <ColorPicker label={t`Color`} value={fill.color} onChange={(color) => onChange({ ...fill, color })} />
          <Toggle label={t`Gradient`} on={!!fill.color2} onChange={(on) => onChange(on ? { ...fill, color2: "#3B82F6", angle: 90 } : { color: fill.color })}>
            <ColorPicker label={t`Second color`} value={fill.color2 ?? "#3B82F6"} onChange={(color2) => onChange({ ...fill, color2 })} />
            <Row label={t`Angle`} value={fill.angle ?? 0} max={360} step={5} format={(v) => `${v}°`} onCommit={(angle) => onChange({ ...fill, angle })} />
          </Toggle>
        </>
      )}
    </Toggle>
  );
}

/** A banner takes a fill, an outline and a shadow; a section an outline, a shadow and a tint over its video. */
export function PaintControls({ kind, paint, onChange }: { kind: "banner" | "section"; paint: Paint | undefined; onChange: (p: Paint | undefined) => void }) {
  const set = (patch: Paint) => onChange(patchPaint(paint, patch));
  const { stroke, tint } = paint ?? {};
  const shadow = paint?.shadow ?? kind === "banner"; // banners have a shadow unless it is turned off
  const edges: { value: Edge; label: string }[] = [{ value: "bottom", label: t`Bottom` }, { value: "top", label: t`Top` }, { value: "left", label: t`Left` }, { value: "right", label: t`Right` }];
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-zinc-500"><Trans>Paint</Trans></p>
      {kind === "banner" && <FillControls label={t`Fill`} fill={paint?.fill} fallback="#FFFFFF" onChange={(fill) => set({ fill })} />}
      <Toggle label={t`Outline`} on={!!stroke} onChange={(on) => set({ stroke: on ? { color: "#FFFFFF", width: 6 } : undefined })}>
        {stroke && (
          <>
            <ColorPicker label={t`Outline color`} value={stroke.color} onChange={(color) => set({ stroke: { ...stroke, color } })} />
            <Row label={t`Outline width`} value={stroke.width} max={40} step={1} onCommit={(width) => set({ stroke: { ...stroke, width } })} />
          </>
        )}
      </Toggle>
      <Toggle label={t`Shadow`} on={shadow} onChange={(on) => set({ shadow: on === (kind === "banner") ? undefined : on })} />
      {kind === "section" && (
        <Toggle label={t`Tint`} on={!!tint} onChange={(on) => set({ tint: on ? { color: "#000000", from: "bottom", size: 0.4, strength: 0.6 } : undefined })}>
          {tint && (
            <>
              <ColorPicker label={t`Tint color`} value={tint.color} onChange={(color) => set({ tint: { ...tint, color } })} />
              <Select<Edge> label={t`Tint from`} value={tint.from} onChange={(from) => set({ tint: { ...tint, from } })} options={edges} />
              <Row label={t`Reach`} value={tint.size} max={1} step={0.05} format={percent} onCommit={(size) => set({ tint: { ...tint, size } })} />
              <Row label={t`Strength`} value={tint.strength} max={1} step={0.05} format={percent} onCommit={(strength) => set({ tint: { ...tint, strength } })} />
            </>
          )}
        </Toggle>
      )}
    </div>
  );
}
