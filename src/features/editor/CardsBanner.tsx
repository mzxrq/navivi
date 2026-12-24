import { useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Layers } from "../../components/ui/icons";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { useWorkspace } from "../../hooks/useWorkspace";
import { regenerateJobs, useBackground } from "../../hooks/useBackgroundWork";
import { formatDuration } from "../../services/renderEstimate";
import { legOf } from "../../services/stopRegen";
import type { TimelineData } from "./model";

/** Walking clips rendered before cards were layers: no card item sits on them. */
const bakedLegs = (t: Pick<TimelineData, "segments" | "overlays">) =>
  new Set(t.segments.filter((s) => !t.overlays?.some((o) => o.card && o.segmentId === s.id)).flatMap((s) => legOf(s) ?? []));
export const bakedLegCount = (t: Pick<TimelineData, "segments" | "overlays">): number => bakedLegs(t).size;

/** A themed project with legs whose cards are part of the video: one button makes those legs again, cards as layers. */
export function CardsBanner() {
  const { timeline, settings } = useWorkspace();
  const { jobs, again, pageLayout } = useBackground();
  const [asking, setAsking] = useState(false);

  const legs = bakedLegs(timeline);
  const walks = jobs.filter((j) => (j.kind === "walk" || j.kind === "record") && legs.has(Number(j.id.split(":")[1])) && !again.includes(j.id));
  if (!settings.hud || pageLayout || !walks.length) return null;
  const start = () => {
    setAsking(false);
    regenerateJobs(walks.map((j) => j.id));
  };
  return (
    <div className="flex items-center gap-3 px-3 h-9 shrink-0 text-[12px] bg-amber-50 dark:bg-amber-500/10 border-b border-zinc-200 dark:border-white/5 text-zinc-700 dark:text-zinc-200">
      <Layers className="w-3.5 h-3.5 shrink-0" />
      <span><Trans>Cards on some legs are part of the video.</Trans></span>
      <button type="button" onClick={() => setAsking(true)} className="h-6 px-2.5 rounded-md font-semibold text-white bg-navi hover:brightness-110 transition">
        <Trans>Make cards editable</Trans>
      </button>
      {asking && (
        <Dialog
          title={t`Make cards editable`}
          onClose={() => setAsking(false)}
          footer={
            <>
              <button type="button" className={dialogButton.secondary} onClick={() => setAsking(false)}>{t`Cancel`}</button>
              <button type="button" className={dialogButton.primary} onClick={start}>{t`Make cards editable`}</button>
            </>
          }
        >
          <p className="text-[13px] text-zinc-700 dark:text-zinc-200">
            {t`The legs with cards in the video are drawn again. This takes about ${formatDuration(walks.reduce((sum, j) => sum + j.seconds, 0))}.`}
          </p>
        </Dialog>
      )}
    </div>
  );
}
