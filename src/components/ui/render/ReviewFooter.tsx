import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckCircle, Film, Loader2, RotateCcw } from "../icons";
import { Switch } from "../Switch";
import type { RenderSession } from "../../../hooks/useRenderSession";

/** The review step's actions. */
export function ReviewFooter({ session }: { session: RenderSession }) {
  const {
    pickedClips, pickedVoices, handleRedo, handleStitchAndExport, isRedoing, redoInBackground,
    setRedoInBackground, setIsRendering, setEditorMode, metadata, autoLoadTimeline,
  } = session;

  return (
    <div className="px-5 sm:px-6 py-3 border-t border-zinc-100 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 flex flex-wrap items-center justify-between gap-3 shrink-0">
      <div className="min-w-0 flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <span className="text-[12px] text-zinc-500 min-w-0">
          {pickedClips + pickedVoices === 0
            ? t`Nothing selected. Accept to export, or mark what to redo.`
            : t`Selected to redo: clips ${pickedClips}, voices ${pickedVoices}`}
        </span>
        {pickedClips + pickedVoices > 0 && (
          <label className="flex items-center gap-2 text-[12px] text-zinc-600 dark:text-zinc-300 cursor-pointer">
            <Switch checked={redoInBackground} onChange={setRedoInBackground} label={t`Redo in the background`} disabled={isRedoing} />
            <Trans>Redo in the background</Trans>
          </label>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2 ml-auto">
        <button
          disabled={isRedoing}
          onClick={async () => {
            if (metadata.directory_path) {
              await autoLoadTimeline(metadata.directory_path);
            }
            setIsRendering(false);
            setEditorMode("timeline");
          }}
          className="h-9 px-3.5 rounded-lg text-[13px] font-medium text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-40 transition-colors flex items-center gap-2"
        >
          <Film className="w-4 h-4" />
          <Trans>Customize in Timeline</Trans>
        </button>
        <button
          disabled={isRedoing || pickedClips + pickedVoices === 0}
          onClick={handleRedo}
          className="h-9 px-3.5 rounded-lg text-[13px] font-semibold bg-amber-500 text-white hover:brightness-110 disabled:opacity-40 disabled:pointer-events-none transition flex items-center gap-2"
        >
          {isRedoing ? <Loader2 className="w-4 h-4 animate-spin" /> : <RotateCcw className="w-4 h-4" />}
          <Trans>Redo selected</Trans>
        </button>
        <button
          disabled={isRedoing}
          onClick={() => handleStitchAndExport(false)}
          className={`h-9 px-4 rounded-lg text-[13px] font-semibold transition flex items-center gap-2 disabled:opacity-40 disabled:pointer-events-none ${
            pickedClips + pickedVoices === 0
              ? "bg-navi text-white hover:brightness-110"
              : "text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5"
          }`}
        >
          <CheckCircle className="w-4 h-4" />
          <Trans>Accept and export</Trans>
        </button>
      </div>
    </div>
  );
}
