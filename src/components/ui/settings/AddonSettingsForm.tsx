import type { AddonSetting } from "../../../hooks/useAddons";
import { Segmented } from "../Segmented";
import { Slider } from "../Slider";
import { Switch } from "../Switch";

type Values = Record<string, unknown>;

interface Props {
  schema: Record<string, AddonSetting>;
  values: Values | undefined;
  onChange: (values: Values) => void;
}

const input =
  "h-8 min-w-0 px-2.5 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[13px] text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi focus:ring-2 focus:ring-navi/20 transition";

// The settings form an add-on's manifest asks for, one row per field (label left, control right). The name of a field is its label.
// Python checks the values against the same schema and falls back to the default for one that does not fit.
export function AddonSettingsForm({ schema, values, onChange }: Props) {
  const entries = Object.entries(schema);
  if (!entries.length) return null;
  return (
    <div className="space-y-2.5">
      {entries.map(([name, spec]) => {
        const value = values?.[name] ?? spec.default;
        const set = (next: unknown) => onChange({ ...values, [name]: next });
        return (
          <div key={name} className="flex items-center justify-between gap-3">
            <span className="text-[13px] text-zinc-700 dark:text-zinc-200">{spec.label ?? name}</span>
            {spec.type === "switch" ? (
              <Switch checked={value === true} onChange={set} label={spec.label ?? name} />
            ) : spec.type === "number" ? (
              <Slider
                className="w-40"
                label={spec.label ?? name}
                value={typeof value === "number" ? value : spec.min ?? 0}
                min={spec.min ?? 0}
                max={spec.max ?? 100}
                step={spec.step ?? 1}
                onCommit={set}
              />
            ) : spec.type === "choice" ? (
              <Segmented compact value={String(value)} onChange={set} options={(spec.choices ?? []).map((c) => ({ id: c, label: c }))} />
            ) : (
              <input className={`${input} w-48`} value={typeof value === "string" ? value : ""} onChange={(e) => set(e.target.value)} />
            )}
          </div>
        );
      })}
    </div>
  );
}
