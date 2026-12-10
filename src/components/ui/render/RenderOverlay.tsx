import { createPortal } from "react-dom";
import { PipelineLogPanel } from "./PipelineLogPanel";
import { ReviewStep } from "./ReviewStep";
import { useRenderSession } from "../../../hooks/useRenderSession";
import { BackgroundPill } from "./BackgroundPill";
import { OnHoldPill } from "./OnHoldPill";
import { WizardHeader } from "./WizardHeader";
import { GeneratingView } from "./GeneratingView";
import { ExportingView } from "./ExportingView";
import { FinishedView } from "./FinishedView";
import { ReviewFooter } from "./ReviewFooter";
import { ErrorFooter } from "./ErrorFooter";
import { RenderWarnings } from "./RenderWarnings";

export function RenderOverlay() {
  const session = useRenderSession();
  const {
    activeAudioId, currentView, edits, handlePlay, hardwareSpec, isBackgroundRender, isLogOpen, isRedoing,
    isRenderCollapsed, isRendering, pipelineLog, redoInBackground, reviewRows, selection, setEdits,
    setIsLogOpen, setSelection, status, step,
  } = session;
  // StatusBar (h-7) is only mounted in the editor view (see App.tsx).
  const bottomInset = currentView === "editor" ? "bottom-7" : "bottom-0";

  if (!isRendering) return null;

  if (isRenderCollapsed && isBackgroundRender) return <BackgroundPill session={session} />;
  if (isRenderCollapsed) return <OnHoldPill session={session} />;

  // --- FULL MODAL WIZARD ---
  // The overlay is pinned between the custom TitleBar (h-10) and StatusBar (h-7),
  // both z-9999, so no part of the modal can slide underneath them. The modal
  // never exceeds that area: the wizard body and the log scroll internally.
  return createPortal(
    <div
      style={{ zIndex: 9998 }}
      className={`fixed inset-x-0 top-10 ${bottomInset} pointer-events-auto flex overflow-hidden p-3 sm:p-5 short:p-2 animate-in fade-in duration-300`}
    >
      <div className="m-auto flex flex-col lg:flex-row gap-3 w-full max-w-7xl h-full max-h-215 min-h-0 pointer-events-none">
        <div className="flex-1 min-h-0 min-w-0 bg-white dark:bg-zinc-950 rounded-2xl shadow-[0_0_80px_-15px_rgba(0,0,0,0.5)] border border-zinc-200 dark:border-zinc-800/80 flex flex-col overflow-hidden animate-in zoom-in-95 duration-400 pointer-events-auto select-none">
          <WizardHeader session={session} />

          {/* Dynamic Wizard Body */}
          <div className="flex-1 min-h-0 bg-white dark:bg-zinc-950 overflow-y-auto custom-scrollbar flex flex-col">
            {/* STEP 1: GENERATING */}
            {step === "generating" && <GeneratingView session={session} />}

            {/* STEP 2: VERIFYING / ASSET REVIEW */}
            {step === "verifying" && pipelineLog.warnings.length > 0 && (
              <div className="shrink-0 flex justify-center px-5 pt-3">
                <RenderWarnings warnings={pipelineLog.warnings} />
              </div>
            )}
            {step === "verifying" && (
              <ReviewStep
                rows={reviewRows}
                selection={selection}
                onSelection={setSelection}
                edits={edits}
                onEdits={setEdits}
                playingId={activeAudioId}
                onPlay={handlePlay}
                videoRedoGoesTo={redoInBackground ? "background" : hardwareSpec.isHighSpec ? "timeline" : "map"}
                busy={isRedoing}
              />
            )}

            {step === "exporting" && <ExportingView session={session} />}

            {/* STEP 4: FINISHED / EXPORT COMPLETE */}
            {step === "finished" && <FinishedView session={session} />}
          </div>

          {/* Action footer for the review step */}
          {step === "verifying" && <ReviewFooter session={session} />}

          {/* Error Fallback */}
          {status === "error" && <ErrorFooter session={session} />}
        </div>

        {/* Pipeline log — a fixed-height, collapsible strip when stacked
            (< lg); a full-height side column when side by side. */}
        <PipelineLogPanel
          log={pipelineLog}
          isRunning={
            status === "processing" &&
            (step === "generating" || step === "exporting")
          }
          isOpen={isLogOpen}
          onToggleOpen={() => setIsLogOpen((open) => !open)}
        />
      </div>
    </div>,
    document.body,
  );
}
