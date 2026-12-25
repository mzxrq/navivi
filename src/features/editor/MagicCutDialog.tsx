import { useEffect, useMemo, useState } from "react";
import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { Slider } from "../../components/ui/Slider";
import { useUI } from "../../hooks/useUI";
import { callSidecarUtility } from "../../services/sidecar";
import { cleanKey, useCleaned } from "./cleanAudio";
import { filesToHear, leavesOverview, longPauses, magicCut, savedBy, type Silence } from "./magicCut";
import type { TimelineData } from "./model";
import { inProject } from "./player";
import type { Selection } from "./TimelinePane";

const SHORTEST = 0.1;

/** Shortens the long pauses of the selected clip or sound, else of the whole video. */
export function MagicCutDialog({ timeline, scope, projectDir, commit, onClose }: { timeline: TimelineData; scope: Selection; projectDir: string; commit: (t: TimelineData) => void; onClose: () => void }) {
  const { showToast } = useUI();
  const cleaned = useCleaned();
  const [longer, setLonger] = useState(0.6);
  const [keep, setKeep] = useState(0.3);
  const [silences, setSilences] = useState<ReadonlyMap<string, Silence[]> | null>(null);

  useEffect(() => {
    let open = true;
    void (async () => {
      const found = new Map<string, Silence[]>();
      for (const s of filesToHear(timeline, scope)) {
        const path = (s.clean && cleaned.get(cleanKey(projectDir, s.path))?.file) || s.path;
        const reply = await callSidecarUtility<{ silences: Silence[] }>("silences", { path: inProject(projectDir, path), longer: SHORTEST });
        if (!open) return;
        if (reply.success) found.set(s.path, reply.silences);
        else showToast(reply.error, "error");
      }
      if (open) setSilences(found);
    })();
    return () => void (open = false);
  }, []);

  const result = useMemo(() => silences && savedBy(longPauses(timeline, scope, longer, silences), keep), [timeline, scope, longer, silences, keep]);
  const chosen = scope?.type === "segment" ? timeline.segments.find((s) => s.id === scope.id) : scope?.type === "sound" ? timeline.sounds?.find((s) => s.id === scope.id) : undefined;
  const s = result?.saved.toFixed(1);
  const row = (name: string, value: number, set: (v: number) => void, min: number, max: number) => (
    <div className="flex items-center gap-3">
      <span className="w-36 shrink-0">{name}</span>
      <Slider label={name} className="min-w-0 flex-1" value={value} min={min} max={max} step={0.1} onCommit={(v) => set(+v.toFixed(1))} />
      <span className="w-9 shrink-0 text-right tabular-nums">{value.toFixed(1)} s</span>
    </div>
  );

  return (
    <Dialog
      width="w-[420px]"
      onClose={onClose}
      title={<Trans>Magic cut</Trans>}
      footer={
        <>
          <button type="button" autoFocus onClick={onClose} className={dialogButton.secondary}>
            <Trans>Cancel</Trans>
          </button>
          <button type="button" disabled={!result?.cuts} onClick={() => (commit(magicCut(timeline, longPauses(timeline, scope, longer, silences!), keep)), onClose())} className={dialogButton.primary}>
            <Trans>Magic cut</Trans>
          </button>
        </>
      }
    >
      <div className="space-y-3 text-[13px] text-zinc-600 dark:text-zinc-300">
        <p className="font-medium text-zinc-900 dark:text-zinc-100">{chosen ? chosen.label : t`Whole video`}</p>
        {row(t`Pauses longer than`, longer, setLonger, 0.3, 2)}
        {row(t`Shorten to`, keep, setKeep, SHORTEST, 1)}
        <p aria-live="polite">{!result ? t`Loading…` : result.cuts ? plural(result.cuts, { one: `# pause, ${s} s shorter`, other: `# pauses, ${s} s shorter` }) : t`No long pauses found`}</p>
        {leavesOverview(timeline, scope) && <p className="text-[12px] text-zinc-500 dark:text-zinc-400">{t`The course overview is left out, because its cards follow the voice.`}</p>}
      </div>
    </Dialog>
  );
}
