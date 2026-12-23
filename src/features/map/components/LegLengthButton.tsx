import { useEffect, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { Check } from "../../../components/ui/icons";
import type { Waypoint } from "../../../types";

export const MIN_LEG_SECONDS = 2;
export const MAX_LEG_SECONDS = 600;
const DEFAULT_SET_SECONDS = 10;

export const clampLegSeconds = (n: number) => Math.min(MAX_LEG_SECONDS, Math.max(MIN_LEG_SECONDS, Math.round(n * 10) / 10));

export function LegLengthButton({ wp }: { wp: Waypoint }) {
  const { updateWaypoint, setIsDirty } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(String(wp.legSeconds ?? DEFAULT_SET_SECONDS));
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    setDraft(String(wp.legSeconds ?? DEFAULT_SET_SECONDS));
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const closeOnEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", close);
    window.addEventListener("keydown", closeOnEsc, true);
    return () => {
      document.removeEventListener("mousedown", close);
      window.removeEventListener("keydown", closeOnEsc, true);
    };
  }, [open, wp.legSeconds]);

  const setLength = (legSeconds: number | undefined) => {
    updateWaypoint(wp.id, { legSeconds });
    setIsDirty(true);
  };

  const commitDraft = () => {
    const n = Number(draft);
    if (!Number.isFinite(n) || n <= 0) return setDraft(String(wp.legSeconds ?? DEFAULT_SET_SECONDS));
    const v = clampLegSeconds(n);
    setDraft(String(v));
    if (v !== wp.legSeconds) setLength(v);
  };

  const set = wp.legSeconds !== undefined;
  const option = (selected: boolean, label: string, onPick: () => void) => (
    <button
      type="button"
      role="menuitemradio"
      aria-checked={selected}
      onClick={onPick}
      className={`w-full flex items-center gap-2 h-7 px-2 rounded-md text-[12px] transition-colors hover:bg-zinc-100 dark:hover:bg-white/5 ${
        selected ? "text-zinc-900 dark:text-zinc-100 font-medium" : "text-zinc-600 dark:text-zinc-400"
      }`}
    >
      <span className="flex-1 text-left">{label}</span>
      {selected && <Check className="w-3.5 h-3.5 text-navi" />}
    </button>
  );

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen(!open);
        }}
        aria-haspopup="menu"
        aria-expanded={open}
        title={t`Leg length`}
        className={`flex items-center h-6 px-1.5 rounded-md text-[11px] font-medium tabular-nums transition-colors ${
          open
            ? "bg-zinc-200/80 text-zinc-900 dark:bg-white/10 dark:text-zinc-100"
            : set
              ? "text-navi hover:bg-zinc-100 dark:hover:bg-white/5"
              : "text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 dark:hover:text-zinc-100 dark:hover:bg-white/5"
        }`}
      >
        {set ? `${wp.legSeconds} ${t`seconds`}` : t`Automatic`}
      </button>

      {open && (
        <div
          role="menu"
          aria-label={t`Leg length`}
          onClick={(e) => e.stopPropagation()}
          className="absolute left-0 top-full mt-1 z-50 w-48 p-1 rounded-lg bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-white/10 shadow-lg animate-in fade-in zoom-in-95 duration-100"
        >
          <div className="px-2 pt-1 pb-1.5 text-[11px] font-medium text-zinc-500">
            <Trans>Leg length</Trans>
          </div>
          {option(!set, t`Automatic`, () => setLength(undefined))}
          {option(set, t`Set length`, () => setLength(clampLegSeconds(Number(draft) || DEFAULT_SET_SECONDS)))}
          {set && (
            <label className="flex items-center gap-2 px-2 pt-1 pb-1.5 text-[12px] text-zinc-600 dark:text-zinc-400">
              <input
                type="number"
                min={MIN_LEG_SECONDS}
                max={MAX_LEG_SECONDS}
                step={0.5}
                value={draft}
                aria-label={t`Leg length`}
                onChange={(e) => setDraft(e.target.value)}
                onBlur={commitDraft}
                onKeyDown={(e) => {
                  if (e.key === "Enter") commitDraft();
                }}
                className="w-20 h-7 px-2 rounded-md bg-zinc-100 dark:bg-white/5 text-zinc-900 dark:text-zinc-100 tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-navi"
              />
              <Trans>seconds</Trans>
            </label>
          )}
        </div>
      )}
    </div>
  );
}
