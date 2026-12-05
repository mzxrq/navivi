import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckCircle, Loader2, XCircle } from "../icons";
import { createPortal } from "react-dom";
import { lastPipelineError } from "../../../utils/pipelineLog";
import type { RenderSession } from "../../../hooks/useRenderSession";

/** A redo (or a preview run) while the user works in the timeline editor. */
export function BackgroundPill({ session }: { session: RenderSession }) {
  const {
    restart, previewRun, stageText, handleCancel, step, progress, pipelineLog, status, backgroundLabel,
    elapsedSeconds, setIsRendering, setIsRenderCollapsed, setIsBackgroundRender,
  } = session;

  const running = status === "processing" && step === "generating";
  const failed = status === "error";
  const ready = step === "verifying";
  const tone = failed ? "red" : ready ? "emerald" : "navi";

  return createPortal(
    <div className="fixed bottom-10 right-4 z-99999 animate-in slide-in-from-bottom-5 duration-300">
      <div className="w-[min(22rem,calc(100vw-2rem))] rounded-xl border border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl shadow-[0_10px_40px_-10px_rgba(0,0,0,0.5)] p-3.5 flex flex-col gap-2.5">
        <div className="flex items-start gap-2.5">
          <div
            className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
              tone === "red" ? "bg-red-500/10 text-red-500" : tone === "emerald" ? "bg-emerald-500/10 text-emerald-500" : "bg-navi/10 text-navi"
            }`}
          >
            {failed ? <XCircle className="w-4 h-4" /> : ready ? <CheckCircle className="w-4 h-4" /> : <Loader2 className="w-4 h-4 animate-spin" />}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-[13px] font-medium text-zinc-900 dark:text-zinc-100">
              {failed
                ? previewRun.current ? t`Generation failed` : t`The redo failed`
                : ready
                  ? t`Redo finished`
                  : status === "cancelling"
                    ? t`Cancelling...`
                    : previewRun.current ? t`Generating in the background` : t`Redoing in the background`}
            </p>
            <p className="text-[11px] text-zinc-500 dark:text-zinc-400 truncate" title={failed ? (lastPipelineError(pipelineLog) ?? "") : undefined}>
              {failed
                ? (lastPipelineError(pipelineLog) ?? t`An unknown error occurred during rendering.`)
                : ready
                  ? t`${backgroundLabel} ready to check`
                  : previewRun.current ? stageText() : `${backgroundLabel} · ${stageText()}`}
            </p>
          </div>
          {running && (
            <span className="text-[11px] tabular-nums text-zinc-400 shrink-0">
              {Math.floor(elapsedSeconds / 60)}:{(elapsedSeconds % 60).toString().padStart(2, "0")}
            </span>
          )}
        </div>

        {running && (
          <div className="h-1 rounded-full bg-zinc-100 dark:bg-white/10 overflow-hidden">
            <div className="h-full bg-navi rounded-full transition-all duration-300" style={{ width: `${progress}%` }} />
          </div>
        )}

        <p className="text-[11px] leading-snug text-zinc-400">
          {ready
            ? t`Review them, or carry on in the timeline editor.`
            : failed
              ? previewRun.current ? t`Open Details to see what went wrong.` : t`The files that were removed will be made again the next time you generate.`
              : previewRun.current
                ? t`You're watching the last version. The new one opens for review when it finishes.`
                : t`Keep working in the timeline editor. Export is available when it finishes.`}
        </p>

        <div className="flex items-center gap-1.5 -mb-0.5">
          {running && (
            <button onClick={handleCancel} className="h-7 px-2.5 rounded-md text-[12px] text-zinc-500 hover:text-red-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors">
              <Trans>Cancel</Trans>
            </button>
          )}
          {(ready || failed) && (
            <button onClick={() => setIsRendering(false)} className="h-7 px-2.5 rounded-md text-[12px] text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors">
              <Trans>Dismiss</Trans>
            </button>
          )}
          {failed && (
            <button
              onClick={restart}
              className="h-7 px-2.5 rounded-md text-[12px] text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors"
            >
              <Trans>Retry</Trans>
            </button>
          )}
          <button
            onClick={() => {
              if (ready) setIsBackgroundRender(false);
              setIsRenderCollapsed(false);
            }}
            className={`ml-auto h-7 px-3 rounded-md text-[12px] font-medium transition ${
              ready ? "bg-navi text-white hover:brightness-110" : "text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5"
            }`}
          >
            {ready ? <Trans>Review</Trans> : <Trans>Details</Trans>}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
