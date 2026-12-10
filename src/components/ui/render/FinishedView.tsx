import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckCircle, Film, Folder } from "../icons";
import type { RenderSession } from "../../../hooks/useRenderSession";
import { RenderWarnings } from "./RenderWarnings";

/** Step 4: the export is done. */
export function FinishedView({ session }: { session: RenderSession }) {
  const {
    handleOpenExplorer, isQuickExportDone, exportedVideoPath, setIsRendering, setEditorMode, metadata, autoLoadTimeline,
    pipelineLog, exportWarnings,
  } = session;
  const warnings = [...pipelineLog.warnings, ...exportWarnings];

  return (
    <div className="flex-1 flex flex-col items-center justify-center text-center animate-in zoom-in-95 duration-500 py-10 short:py-5 px-5 sm:px-6">
      <div className="w-20 h-20 short:w-14 short:h-14 bg-emerald-50 dark:bg-emerald-500/10 rounded-full flex items-center justify-center mx-auto mb-6 short:mb-3">
        <CheckCircle className="w-10 h-10 text-emerald-500" />
      </div>
      <h3 className="text-2xl font-bold text-zinc-900 dark:text-zinc-100 mb-2">
        {isQuickExportDone
          ? t`Quick Export Complete!`
          : t`Video Exported Successfully!`}
      </h3>
      <p className="text-sm text-zinc-500 max-w-md mb-6 leading-relaxed">
        {isQuickExportDone
          ? t`All media was automatically generated, stitched, and exported to your project folder without stopping for manual review`
          : t`Assets accepted and stitched into your final deliverable video`}
      </p>

      {warnings.length > 0 && <div className="mb-4 w-full flex justify-center"><RenderWarnings warnings={warnings} /></div>}

      {isQuickExportDone && (
        <div className="bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/40 rounded-xl p-3 max-w-md text-left mb-6">
          <p className="text-[11px] text-amber-800 dark:text-amber-300">
            <Trans>
              💡 <strong>Quick Export Notice:</strong> To customize
              individual video clips or fix TTS pronunciation, uncheck
              "Quick Export" in generation settings and re-run.
            </Trans>
          </p>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-center gap-3">
        {exportedVideoPath && (
          <button
            onClick={() => handleOpenExplorer(exportedVideoPath)}
            className="px-5 py-2.5 bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-semibold rounded-xl transition-all flex items-center gap-2"
          >
            <Film className="w-4 h-4" /> <Trans>Show Video</Trans>
          </button>
        )}
        <button
          onClick={() => handleOpenExplorer()}
          className="px-5 py-2.5 bg-zinc-100 hover:bg-zinc-200 text-zinc-800 dark:bg-zinc-800 dark:hover:bg-zinc-700 dark:text-zinc-200 text-xs font-semibold rounded-xl transition-all flex items-center gap-2"
        >
          <Folder className="w-4 h-4" />{" "}
          <Trans>Open Project Folder</Trans>
        </button>
        {!isQuickExportDone && (
          <button
            onClick={async () => {
              if (metadata.directory_path) {
                await autoLoadTimeline(metadata.directory_path);
              }
              setIsRendering(false);
              setEditorMode("timeline");
            }}
            className="px-5 py-2.5 bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-semibold rounded-xl transition-all flex items-center gap-2"
          >
            <Film className="w-4 h-4" />{" "}
            <Trans>View in Timeline</Trans>
          </button>
        )}
        <button
          onClick={() => setIsRendering(false)}
          className="px-6 py-2.5 bg-navi hover:brightness-110 text-white text-xs font-bold rounded-xl shadow-lg shadow-navi/20 transition-all flex items-center gap-2"
        >
          <CheckCircle className="w-4 h-4" /> <Trans>Done</Trans>
        </button>
      </div>
    </div>
  );
}
