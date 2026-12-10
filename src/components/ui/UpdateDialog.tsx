import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Dialog, dialogButton } from "./Dialog";
import { useUpdate } from "../../hooks/useUpdate";
import { useInstalls } from "../../hooks/useInstalls";
import { useUI } from "../../hooks/useUI";
import { closeUpdateDialog, downloadUpdate, skipUpdate } from "../../services/updater";

/** `onRestart` belongs to the title bar, which asks about unsaved changes first. */
export function UpdateDialog({ onRestart }: { onRestart: () => void }) {
  const { info, phase, percent, error, dialogOpen } = useUpdate();
  const { isRendering, isBackgroundRender } = useUI();
  const installing = useInstalls().some((j) => j.state === "running");

  if (!dialogOpen || !info?.available) return null;

  const busy = isRendering || isBackgroundRender || installing;
  const version = info.latestVersion;
  const megabytes = Math.round(info.size / 1_048_576);
  const busyText = t`Wait for the render or installation to finish.`;

  return (
    <Dialog
      width="w-[28rem]"
      title={t`Navivi ${version} is available`}
      subtitle={t`You have ${info.currentVersion} · ${megabytes} MB download`}
      onClose={closeUpdateDialog}
      footer={
        <>
          {phase === "idle" && (
            <button type="button" className={`${dialogButton.secondary} mr-auto`} onClick={() => void skipUpdate()}>
              <Trans>Skip this version</Trans>
            </button>
          )}
          <button type="button" className={dialogButton.secondary} onClick={closeUpdateDialog}>
            <Trans>Later</Trans>
          </button>
          {phase === "ready" || phase === "installing" ? (
            <span title={busy ? busyText : undefined}>
              <button type="button" className={dialogButton.primary} disabled={busy || phase === "installing"} onClick={onRestart}>
                <Trans>Restart & Update</Trans>
              </button>
            </span>
          ) : (
            <button type="button" className={dialogButton.primary} disabled={phase !== "idle"} onClick={() => void downloadUpdate()}>
              <Trans>Update now</Trans>
            </button>
          )}
        </>
      }
    >
      <div className="space-y-3 pb-1">
        {info.notes && (
          <p className="max-h-48 overflow-auto whitespace-pre-wrap text-[13px] leading-relaxed text-zinc-600 dark:text-zinc-300">{info.notes}</p>
        )}
        {phase === "downloading" && (
          <div className="space-y-1">
            <div className="flex justify-between text-[11px] text-zinc-500 dark:text-zinc-400">
              <span>{t`Downloading`}</span>
              <span className="tabular-nums">{percent}%</span>
            </div>
            <div className="h-1 rounded-full overflow-hidden bg-zinc-200 dark:bg-white/10">
              <div className="h-full bg-navi transition-all duration-300" style={{ width: `${percent}%` }} />
            </div>
          </div>
        )}
        {phase === "ready" && busy && <p className="text-[12px] text-zinc-500 dark:text-zinc-400">{busyText}</p>}
        {error && (
          <div className="rounded-lg bg-red-500/10 px-3 py-2 text-[12px] leading-snug text-red-600 dark:text-red-400 break-words">
            {error === "BUSY" ? busyText : error}
          </div>
        )}
      </div>
    </Dialog>
  );
}
