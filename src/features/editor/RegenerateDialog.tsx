import { useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Checkbox } from "../../components/ui/Checkbox";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { Clock } from "../../components/ui/icons";
import { Switch } from "../../components/ui/Switch";
import { regenerateParts, useBackground } from "../../hooks/useBackgroundWork";
import { useWorkspace } from "../../hooks/useWorkspace";
import { PART_GROUPS, partsOf, type PartGroup } from "../../services/background";
import { formatDuration } from "../../services/renderEstimate";

const row = "flex items-center gap-2.5 -mx-1 px-1 h-9 rounded-md text-[13px] text-zinc-800 dark:text-zinc-200 cursor-pointer hover:bg-zinc-50 dark:hover:bg-white/5";

/** Pick kinds of parts to make again; the work itself goes on in the background. */
export function RegenerateDialog({ onClose, onExport }: { onClose: () => void; onExport: () => void }) {
  const { jobs, pageLayout } = useBackground();
  const [all, setAll] = useState(false);
  const { waypoints, setWaypoints, setIsDirty } = useWorkspace();
  const [picked, setPicked] = useState<PartGroup[]>([]);

  const label: Record<PartGroup, string> = { voice: t`Voiceover`, walk: t`Route videos`, clip: t`Photo clips`, cards: t`Title and ending cards` };
  const locked = (stop: number) => !!waypoints[stop]?.lockNarrationAudio;
  const groups = (Object.keys(PART_GROUPS) as PartGroup[]).filter((g) => partsOf(jobs, [g], locked).length);
  const chosen = groups.filter((g) => picked.includes(g));
  const secondsOf = (list: PartGroup[]) => partsOf(jobs, list, locked).reduce((sum, j) => sum + j.seconds, 0);
  const toggle = (group: PartGroup) => setPicked((all) => (all.includes(group) ? all.filter((g) => g !== group) : [...all, group]));

  const active = waypoints.filter((w) => !w.skipAssetGeneration && !w.isStub);
  const allLocked = active.length > 0 && active.every((w) => w.lockNarrationAudio);
  const lockAll = (on: boolean) => {
    const ids = new Set(active.map((w) => w.id));
    setWaypoints((prev) => prev.map((w) => (ids.has(w.id) ? { ...w, lockNarrationAudio: on || undefined } : w)));
    setIsDirty(true);
  };

  return (
    <Dialog
      width="w-[420px]"
      onClose={onClose}
      title={<Trans>Regenerate parts</Trans>}
      footer={
        <>
          <button type="button" onClick={onClose} className={dialogButton.secondary}>
            <Trans>Cancel</Trans>
          </button>
          <button type="button" disabled={pageLayout ? !all : !chosen.length} onClick={() => (pageLayout ? onExport() : regenerateParts(chosen), onClose())} className={dialogButton.primary}>
            <Trans>Regenerate</Trans>
          </button>
        </>
      }
    >
      <div className="flex items-start justify-between gap-3">
        <p className="text-[12px] leading-snug text-zinc-500 dark:text-zinc-400">
          {pageLayout ? <Trans>This project is made in one go when you export it.</Trans> : <Trans>Choose what to make again. The current version stays until the new one is ready.</Trans>}
        </p>
        {!pageLayout && (
        <button
          type="button"
          onClick={() => setPicked(chosen.length ? [] : groups)}
          className="shrink-0 h-6 px-2 rounded-md text-[12px] text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors"
        >
          {chosen.length ? <Trans>Keep all</Trans> : <Trans>Select all</Trans>}
        </button>
        )}
      </div>
      <ul className="mt-2 space-y-0.5">
        {pageLayout && (
          <li>
            <label className={row}>
              <Checkbox label={t`Make everything again`} checked={all} onChange={() => setAll(!all)} />
              <span className="flex-1">{t`Make everything again`}</span>
            </label>
          </li>
        )}
        {groups.map((group) => (
          <li key={group}>
            <label className={row}>
              <Checkbox label={label[group]} checked={picked.includes(group)} onChange={() => toggle(group)} />
              <span className="flex-1">{label[group]}</span>
              <span className="text-[12px] tabular-nums text-zinc-500">{formatDuration(secondsOf([group]))}</span>
            </label>
          </li>
        ))}
      </ul>
      <div className="mt-2 pt-3 border-t border-zinc-100 dark:border-white/5 flex items-center gap-3">
        <span className="flex-1 min-w-0">
          <span className="block text-[13px] font-medium text-zinc-800 dark:text-zinc-200">{t`Lock all narration audio`}</span>
          <span className="block text-[11px] text-zinc-500 dark:text-zinc-400 leading-snug">{t`Keeps every stop's current voice take. This run won't re-record any of them, even if ticked above.`}</span>
        </span>
        <Switch checked={allLocked} onChange={lockAll} label={t`Lock all narration audio`} />
      </div>
      {chosen.length > 0 && (
        <p className="mt-3 flex items-center gap-1.5 text-[12px] tabular-nums text-zinc-500 dark:text-zinc-400">
          <Clock className="w-3.5 h-3.5" />
          {t`About ${formatDuration(secondsOf(chosen))} to make`}
        </p>
      )}
    </Dialog>
  );
}
