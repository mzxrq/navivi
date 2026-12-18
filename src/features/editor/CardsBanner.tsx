import { useEffect, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Layers } from "../../components/ui/icons";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { useWorkspace } from "../../hooks/useWorkspace";
import { useUI } from "../../hooks/useUI";
import { fetchRenderEstimate, formatDuration } from "../../services/renderEstimate";
import { legOf } from "../../services/stopRegen";
import type { TimelineData } from "./model";

/** Walking clips rendered before cards were layers: no card item sits on them. */
export const bakedLegCount = (t: Pick<TimelineData, "segments" | "overlays">): number =>
  t.segments.filter((s) => legOf(s) !== null && !t.overlays?.some((o) => o.card && o.segmentId === s.id)).length;

/** A themed project with legs whose cards are part of the video: one button draws those legs again, cards as layers (`force_clean_legs`, for this run only). */
export function CardsBanner() {
  const { timeline, settings, metadata, updateSettings, saveProject } = useWorkspace();
  const { isRendering, setIsRendering, showToast } = useUI();
  const [asking, setAsking] = useState<{ seconds: number | null } | null>(null);
  const [go, setGo] = useState(false);
  const flag = !!settings.force_clean_legs;

  // The flag must be in the saved job_config before the render starts, so the save waits for the settings state to hold it.
  useEffect(() => {
    if (!go || !flag) return;
    setGo(false);
    saveProject().then(() => setIsRendering(true), (e) => showToast(t`Could not start the render: ${String(e instanceof Error ? e.message : e)}`, "error"));
  }, [go, flag]);

  // One run only: once that render has been seen and is over, later renders keep the clean legs they have.
  const seen = useRef(false);
  useEffect(() => {
    if (!flag) seen.current = false;
    else if (isRendering) seen.current = true;
    else if (seen.current) updateSettings({ force_clean_legs: false });
  }, [flag, isRendering]);

  if (!settings.hud || isRendering || bakedLegCount(timeline) === 0) return null;
  const ask = async () => {
    await saveProject().catch(() => undefined);
    const estimate = await fetchRenderEstimate(metadata.directory_path);
    setAsking({ seconds: estimate?.total_seconds ?? null });
  };
  return (
    <div className="flex items-center gap-3 px-3 h-9 shrink-0 text-[12px] bg-amber-50 dark:bg-amber-500/10 border-b border-zinc-200 dark:border-white/5 text-zinc-700 dark:text-zinc-200">
      <Layers className="w-3.5 h-3.5 shrink-0" />
      <span><Trans>Cards on some legs are part of the video.</Trans></span>
      <button type="button" onClick={() => void ask()} className="h-6 px-2.5 rounded-md font-semibold text-white bg-navi hover:brightness-110 transition">
        <Trans>Make cards editable</Trans>
      </button>
      {asking && (
        <Dialog
          title={t`Make cards editable`}
          onClose={() => setAsking(null)}
          footer={
            <>
              <button type="button" className={dialogButton.secondary} onClick={() => setAsking(null)}>{t`Cancel`}</button>
              <button type="button" className={dialogButton.primary} onClick={() => { setAsking(null); updateSettings({ force_clean_legs: true }); setGo(true); }}>{t`Make cards editable`}</button>
            </>
          }
        >
          <p className="text-[13px] text-zinc-700 dark:text-zinc-200">
            {asking.seconds === null
              ? t`The legs with cards in the video are drawn again.`
              : t`The legs with cards in the video are drawn again. This takes about ${formatDuration(asking.seconds)}.`}
          </p>
        </Dialog>
      )}
    </div>
  );
}
