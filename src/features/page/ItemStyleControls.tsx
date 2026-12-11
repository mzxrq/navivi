import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ColorPicker } from "../../components/ui/ColorPicker";
import { Select } from "../../components/ui/Select";
import { Slider } from "../../components/ui/Slider";
import { Switch } from "../../components/ui/Switch";
import { FillControls } from "./PaintControls";
import { ShapeControls } from "./ShapeControls";
import { hasText, Item, ItemStyle } from "./pageModel";

/** One banner item's own look; a value back at its default is removed from `style`. */
export function ItemStyleControls({ type, style, onChange }: { type: Item["type"]; style: ItemStyle | undefined; onChange: (s: ItemStyle | undefined) => void }) {
  const set = (patch: ItemStyle) => {
    const next = Object.fromEntries(Object.entries({ ...style, ...patch }).filter(([, v]) => v !== undefined));
    onChange(Object.keys(next).length ? next : undefined);
  };
  return (
    <div className="flex flex-col gap-3">
      {hasText(type) && (
        <>
          <div>
            <p className="text-[11px] text-zinc-500"><Trans>Size</Trans></p>
            <Slider label={t`Size`} value={style?.size ?? 1} min={0.5} max={2} step={0.1} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => set({ size: Math.abs(v - 1) < 0.01 ? undefined : Math.round(v * 10) / 10 })} />
          </div>
          <div className="text-[11px] text-zinc-500">
            <Trans>Weight</Trans>
            <Select<"default" | "700" | "900"> label={t`Weight`} value={style?.weight ? (`${style.weight}` as "700" | "900") : "default"} onChange={(v) => set({ weight: v === "default" ? undefined : (Number(v) as 700 | 900) })} options={[{ value: "default", label: t`Default` }, { value: "700", label: t`Bold` }, { value: "900", label: t({ message: "Black", context: "font weight" }) }]} />
          </div>
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] text-zinc-800 dark:text-zinc-200"><Trans>Text color</Trans></span>
              <Switch label={t`Text color`} checked={!!style?.color} onChange={(on) => set({ color: on ? "#1A1A1A" : undefined })} />
            </div>
            {style?.color && <ColorPicker label={t`Color`} value={style.color} onChange={(color) => set({ color })} />}
          </div>
        </>
      )}
      <FillControls label={t`Background`} fill={style?.fill} fallback="#FFFFFF" onChange={(fill) => set({ fill })} />
      <ShapeControls shape={style?.shape} onChange={(shape) => set({ shape })} />
      {style && (
        <button type="button" className="self-start text-[12px] text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100" onClick={() => onChange(undefined)}>
          <Trans>Reset style</Trans>
        </button>
      )}
    </div>
  );
}
