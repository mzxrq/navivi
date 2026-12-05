import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckCircle, Cpu, Minimize2, X, XCircle, Zap } from "../icons";
import type { RenderSession } from "../../../hooks/useRenderSession";

/** Project name, run controls and the stepper. */
export function WizardHeader({ session }: { session: RenderSession }) {
  const {
    hardwareSpec, watchPreview, handleCancel, step, status, setIsRenderCollapsed, isBackgroundRender, metadata,
    settings,
  } = session;

  return (
    <div className="px-5 sm:px-6 py-4 short:py-2.5 border-b border-zinc-100 dark:border-zinc-800/80 bg-zinc-50/50 dark:bg-zinc-900/20 shrink-0">
      <div className="flex items-center justify-between gap-4 mb-5 short:mb-2.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2 min-w-0">
            <h2
              className="text-lg short:text-base font-semibold text-zinc-900 dark:text-zinc-100 tracking-tight truncate"
              title={metadata.project_name}
            >
              {metadata.project_name}
            </h2>
            {settings.quick_export && (
              <span className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-500 text-[10px] font-bold shrink-0 text-nowrap">
                <Zap className="w-3 h-3 fill-amber-500" />
                <Trans>Quick Export</Trans>
              </span>
            )}
          </div>
          <p
            className="text-xs text-zinc-500 font-medium flex items-center gap-1.5 mt-0.5 min-w-0"
            title={hardwareSpec.details}
          >
            <Cpu className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">{hardwareSpec.details}</span>
          </p>
        </div>
        {status === "processing" && step === "generating" && (
          <button
            onClick={() => (isBackgroundRender ? setIsRenderCollapsed(true) : watchPreview())}
            className="flex items-center gap-2 px-4 py-2 short:py-1.5 shrink-0 text-zinc-600 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-white/5 text-sm font-medium rounded-lg transition-all text-nowrap"
          >
            <Minimize2 className="w-4 h-4" /> {isBackgroundRender ? <Trans>Keep working</Trans> : <Trans>Watch preview</Trans>}
          </button>
        )}
        {status === "processing" && step === "generating" && (
          <button
            onClick={handleCancel}
            className="flex items-center gap-2 px-4 py-2 short:py-1.5 shrink-0 bg-zinc-100 hover:bg-red-50 text-zinc-600 hover:text-red-600 dark:bg-zinc-800/50 dark:hover:bg-red-500/10 dark:text-zinc-400 dark:hover:text-red-400 text-sm font-medium rounded-lg transition-all text-nowrap"
          >
            <X className="w-4 h-4" /> <Trans>Cancel</Trans>
          </button>
        )}
        {status === "error" && (
          <div className="flex items-center gap-2 shrink-0 text-red-500 bg-red-50 dark:bg-red-500/10 px-4 py-2 short:py-1.5 rounded-lg">
            <XCircle className="w-4 h-4" />
            <span className="text-sm font-medium text-nowrap">
              <Trans>Failed</Trans>
            </span>
          </div>
        )}
      </div>

      {/* Stepper */}
      {/* Equal-width columns keep every circle centred in its column, so
          each connector can span from its own circle's edge to the next
          circle's edge (left: 50% + r, right: -50% + r) at the circles'
          vertical centre, never touching the labels below. */}
      <div className="flex items-start">
        {[
          {
            id: "generating",
            label: t`Build Assets`,
            desc: t`Rendering & Synthesis`,
          },
          {
            id: "verifying",
            label: t`Review Assets`,
            desc: settings.quick_export
              ? t`Auto-skipped (Quick Export)`
              : t`Check Audio & Video`,
          },
          {
            id: "finished",
            label: t`Export`,
            desc: t`Auto-stitched Video`,
          },
        ].map((s, i, steps) => {
          const stepIndex = [
            "generating",
            "verifying",
            "exporting",
            "finished",
          ].indexOf(step);
          const isActive =
            step === s.id ||
            (s.id === "finished" && step === "exporting");
          const isPast = stepIndex > i;
          // The connector to the next step fills once that step is reached.
          const isConnectorDone = stepIndex >= i + 1;
          return (
            <div
              key={s.id}
              className="relative flex-1 min-w-0 flex flex-col items-center gap-2 short:gap-1 px-1"
            >
              {i < steps.length - 1 && (
                <div
                  aria-hidden
                  className="absolute top-5 short:top-3.5 left-[calc(50%+1.75rem)] right-[calc(-50%+1.75rem)] short:left-[calc(50%+1.375rem)] short:right-[calc(-50%+1.375rem)] h-0.5 -translate-y-1/2 rounded-full bg-zinc-200 dark:bg-zinc-800 overflow-hidden"
                >
                  <div
                    className={`h-full bg-navi rounded-full origin-left transition-transform duration-700 ease-in-out ${
                      isConnectorDone ? "scale-x-100" : "scale-x-0"
                    }`}
                  />
                </div>
              )}
              <div
                className={`relative w-10 h-10 short:w-7 short:h-7 shrink-0 rounded-full flex items-center justify-center border-2 text-sm short:text-xs font-medium transition-all duration-300 ${
                  isActive
                    ? "border-navi bg-navi text-white ring-4 short:ring-2 ring-navi/20"
                    : isPast
                      ? "border-navi bg-navi text-white"
                      : "border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-zinc-400"
                }`}
              >
                {isPast ? (
                  <CheckCircle className="w-5 h-5 short:w-4 short:h-4" />
                ) : (
                  i + 1
                )}
              </div>
              <div className="text-center min-w-0 max-w-full">
                <div
                  className={`text-xs font-semibold tracking-wide truncate ${isActive ? "text-navi" : isPast ? "text-zinc-800 dark:text-zinc-200" : "text-zinc-400"}`}
                >
                  {s.label}
                </div>
                <div className="text-[10px] text-zinc-500 mt-0.5 truncate hidden sm:block short:hidden">
                  {s.desc}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
