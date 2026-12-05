import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Maximize2, RotateCcw, Sparkles } from "../icons";
import { createPortal } from "react-dom";
import type { RenderSession } from "../../../hooks/useRenderSession";

/** Generation on hold: a low-spec user was returned to the map editor. */
export function OnHoldPill({ session }: { session: RenderSession }) {
  const {
    handleResumeGeneration, setIsRendering, setIsRenderCollapsed, generationSessionInfo,
  } = session;

  return createPortal(
    <div className="fixed bottom-10 right-4 z-99999 animate-in slide-in-from-bottom-5 duration-300">
      <div className="bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl border border-amber-500/40 rounded-2xl shadow-[0_10px_40px_-10px_rgba(0,0,0,0.5)] p-4 flex flex-col gap-3 max-w-[min(24rem,calc(100vw-2rem))]">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-amber-500/10 flex items-center justify-center text-amber-500">
              <Sparkles className="w-4 h-4 animate-pulse" />
            </div>
            <div>
              <h4 className="text-xs font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-1.5">
                <Trans>Generation On Hold</Trans>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-400">
                  <Trans>Low-Spec Mode</Trans>
                </span>
              </h4>
              <p className="text-[11px] text-zinc-500 truncate max-w-56">
                {generationSessionInfo?.activeLeg ||
                  t`Editing Waypoint on Map`}
              </p>
            </div>
          </div>
          <button
            onClick={() => setIsRenderCollapsed(false)}
            className="p-1 rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800 text-zinc-400 hover:text-zinc-600 transition-colors"
            title={t`Expand Review`}
          >
            <Maximize2 className="w-4 h-4" />
          </button>
        </div>

        <p className="text-[10px] text-zinc-500 dark:text-zinc-400 leading-snug">
          <Trans>
            Edit the image, script, or route mode in the Waypoint Editor.
            Click Resume when ready to re-render
          </Trans>
        </p>

        <div className="flex items-center gap-2 pt-1 border-t border-zinc-100 dark:border-zinc-800/80">
          <button
            onClick={() => {
              setIsRendering(false);
              setIsRenderCollapsed(false);
            }}
            className="px-3 py-1.5 rounded-lg text-xs font-semibold text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
          >
            <Trans>Discard</Trans>
          </button>
          <button
            onClick={() => setIsRenderCollapsed(false)}
            className="px-3 py-1.5 rounded-lg text-xs font-semibold text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
          >
            <Trans>Review Assets</Trans>
          </button>
          <button
            onClick={handleResumeGeneration}
            className="ml-auto px-4 py-1.5 bg-navi hover:brightness-110 text-white rounded-lg text-xs font-bold shadow-md shadow-navi/20 transition-all flex items-center gap-1.5"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <Trans>Resume Generation</Trans>
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
