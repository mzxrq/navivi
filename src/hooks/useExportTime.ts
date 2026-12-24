import { useEffect, useRef } from "react";
import { exportSteps, fullSteps } from "../features/editor/exportPlan";
import { currentWalks } from "../features/editor/live/livePage";
import { useKnownWalks, useLiveWalks } from "../features/editor/live/useLiveWalks";
import { layout } from "../features/editor/model";
import { isMeasured } from "../services/renderEstimate";
import { refreshWork, useBackground } from "./useBackgroundWork";
import { useRenderEstimate } from "./useRenderEstimate";
import { useUI } from "./useUI";
import { useWorkspace } from "./useWorkspace";

/** How long an export would take now, the same sum as in the export window; null while that is not known. */
export function useExportTime(): { seconds: number | null; rough: boolean; measuring: boolean } {
  const { timeline, waypoints, settings, metadata, isDirty } = useWorkspace();
  const { editorMode, isRendering } = useUI();
  const work = useBackground();
  const dir = metadata.directory_path ?? "";
  const onMap = editorMode === "map";
  const { estimate, measuring } = useRenderEstimate(dir, (onMap || work.pageLayout) && !isDirty && !isRendering, waypoints.length);
  const walkStates = work.jobs.filter((j) => /^(walk|record):/.test(j.id)).map((j) => j.state + j.key).join();
  useLiveWalks(onMap && work.jobs.length ? dir : "", walkStates); // in Video the editor asks
  const walks = useKnownWalks(dir);

  const was = useRef(false);
  useEffect(() => {
    if (was.current && !measuring && !isDirty) void refreshWork(); // its times were guesses until now; unsaved edits list them after their save
    was.current = measuring;
  }, [measuring]);

  const sum = (steps: { seconds: number }[]) => steps.reduce((all, s) => all + s.seconds, 0);
  if (work.pageLayout) return { seconds: estimate && sum(fullSteps(estimate.stages)), rough: !!estimate && !isMeasured(estimate), measuring };
  const made = timeline.segments.length > 0;
  const length = made ? layout(timeline).total : work.parts.reduce((all, p) => all + (p.video_duration ?? 0), 0);
  const seconds = walks && work.exportRates ? sum(exportSteps(work.toExport, made ? currentWalks(walks, timeline.segments, waypoints) : walks, work, settings.default_export_resolution ?? "1080p", length)) : null;
  return { seconds, rough: !work.measured, measuring };
}
