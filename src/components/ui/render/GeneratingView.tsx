import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { AlertTriangle, Loader2 } from "../icons";
import { lastPipelineError } from "../../../utils/pipelineLog";
import type { RenderSession } from "../../../hooks/useRenderSession";

/** Step 1: progress ring, or why it failed. */
export function GeneratingView({ session }: { session: RenderSession }) {
  const {
    stageText, progress, pipelineLog, status, elapsedSeconds, settings,
  } = session;

  return (
    <div className="flex-1 flex flex-col items-center justify-center text-center animate-in fade-in duration-500 py-10 short:py-5 px-5 sm:px-6">
      {status === "processing" ? (
        <div className="w-full max-w-2xl mx-auto flex flex-col items-center">
          <div className="relative w-24 h-24 short:w-18 short:h-18 mx-auto mb-6 short:mb-3">
            <div className="absolute inset-0 border-4 border-zinc-100 dark:border-zinc-800 rounded-full"></div>
            <svg
              className="absolute inset-0 w-full h-full -rotate-90"
              viewBox="0 0 100 100"
            >
              <circle
                className="text-navi transition-all duration-300 ease-out"
                strokeWidth="8"
                stroke="currentColor"
                fill="transparent"
                r="46"
                cx="50"
                cy="50"
                strokeDasharray="289.027"
                strokeDashoffset={
                  289.027 - (289.027 * progress) / 100
                }
                strokeLinecap="round"
              />
            </svg>
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="text-xl font-bold text-zinc-900 dark:text-zinc-100">
                {progress}%
              </span>
            </div>
          </div>

          <h3 className="text-2xl short:text-xl font-bold text-zinc-900 dark:text-zinc-100 mb-2">
            {settings.quick_export
              ? t`Generating Assets (Quick Export Mode)...`
              : t`Generating Assets...`}
          </h3>

          <div className="mt-4 short:mt-2 px-5 py-3 bg-zinc-50 dark:bg-zinc-900/60 border border-zinc-200 dark:border-zinc-800 rounded-xl flex items-center justify-between gap-4 w-full max-w-md">
            <div className="flex items-center gap-3 min-w-0">
              <Loader2 className="w-4 h-4 text-navi animate-spin shrink-0" />
              <span className="text-sm font-medium text-zinc-700 dark:text-zinc-300 truncate text-left">
                {stageText()}
              </span>
            </div>
            <div className="text-xs font-semibold text-zinc-400 tabular-nums tracking-wider shrink-0">
              {Math.floor(elapsedSeconds / 60)}:
              {(elapsedSeconds % 60).toString().padStart(2, "0")}
            </div>
          </div>
        </div>
      ) : status === "cancelling" ? (
        <div className="flex flex-col items-center justify-center">
          <Loader2 className="w-12 h-12 text-red-500 animate-spin mb-6 mx-auto" />
          <h3 className="text-xl font-semibold text-zinc-900 dark:text-zinc-100">
            <Trans>Cancelling process...</Trans>
          </h3>
          <p className="text-sm text-zinc-500 mt-2">
            <Trans>Sending interrupt signal to renderer.</Trans>
          </p>
        </div>
      ) : status === "error" ? (
        <div className="flex flex-col items-center justify-center w-full max-w-lg mx-auto text-center">
          <div className="w-20 h-20 short:w-14 short:h-14 bg-red-50 dark:bg-red-500/10 rounded-full flex items-center justify-center mx-auto mb-6 short:mb-3">
            <AlertTriangle className="w-10 h-10 text-red-500" />
          </div>
          <h3 className="text-2xl font-bold text-zinc-900 dark:text-zinc-100 mb-2">
            <Trans>Generation Failed</Trans>
          </h3>
          <div className="mt-4 p-4 bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 rounded-xl text-left w-full">
            <h4 className="text-sm font-bold text-red-800 dark:text-red-400 mb-1">
              <Trans>Error Details:</Trans>
            </h4>
            <p className="text-sm text-red-600 dark:text-red-300 wrap-break-word select-text">
              {lastPipelineError(pipelineLog) ??
                t`An unknown error occurred during rendering.`}
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
