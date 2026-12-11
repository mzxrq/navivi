import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { AlignCenter, AlignLeft, AlignRight, AlignVerticalJustifyCenter, AlignVerticalJustifyEnd, AlignVerticalJustifyStart } from "../../components/ui/icons";
import { Tip } from "../../components/ui/Tip";
import { Box } from "./pageModel";

const percent = (v: number) => Math.round(v * 1000) / 10;

/** The selected box in % of the frame, and buttons that put it against an edge or the middle of the frame. */
export function PositionFields({ box, disabled, sized, onChange }: { box: Box; disabled: boolean; sized: boolean; onChange: (patch: Partial<Box>) => void }) {
  const commit = (key: keyof Box, input: HTMLInputElement) => {
    const v = input.valueAsNumber;
    if (Number.isFinite(v) && v !== percent(box[key])) onChange({ [key]: v / 100 });
    else input.value = String(percent(box[key]));
  };
  const aligns: [string, typeof AlignLeft, Partial<Box>][] = [
    [t`Align left`, AlignLeft, { x: 0 }], [t`Center across`, AlignCenter, { x: (1 - box.w) / 2 }], [t`Align right`, AlignRight, { x: 1 - box.w }],
    [t`Align top`, AlignVerticalJustifyStart, { y: 0 }], [t`Center down`, AlignVerticalJustifyCenter, { y: (1 - box.h) / 2 }], [t`Align bottom`, AlignVerticalJustifyEnd, { y: 1 - box.h }],
  ];
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-zinc-500"><Trans>Position and size (% of the frame)</Trans></p>
      <div className="grid grid-cols-2 gap-1.5">
        {([["x", "X"], ["y", "Y"], ["w", "W"], ["h", "H"]] as const).map(([key, label]) => (
          <label key={key} className="flex items-center gap-1.5 h-8 px-2 rounded-lg border border-zinc-200 dark:border-white/10 text-[12px] text-zinc-500 focus-within:border-navi">
            {label}
            <input type="number" step={0.1} aria-label={label} key={percent(box[key])} defaultValue={percent(box[key])} disabled={disabled || (!sized && (key === "w" || key === "h"))}
              className="w-full min-w-0 bg-transparent text-zinc-800 dark:text-zinc-100 outline-none disabled:opacity-40"
              onBlur={(e) => commit(key, e.currentTarget)} onKeyDown={(e) => { if (e.key === "Enter") commit(key, e.currentTarget); }} />
          </label>
        ))}
      </div>
      <div className="flex justify-between">
        {aligns.map(([label, Icon, patch]) => (
          <button key={label} type="button" aria-label={label} disabled={disabled} onClick={() => onChange(patch)}
            className="relative group/tool size-7 flex items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-30 focus-visible:outline-2 focus-visible:outline-navi">
            <Icon className="size-4" /><Tip label={label} />
          </button>
        ))}
      </div>
    </div>
  );
}
