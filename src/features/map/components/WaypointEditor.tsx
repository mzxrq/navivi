import { useEffect, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { BookOpen } from "../../../components/ui/icons";
import { Tip } from "../../../components/ui/Tip";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { useUI } from "../../../hooks/useUI";
import { mainStops } from "../../../utils/courses";
import { MAX_VIDEOS, WaypointVideos } from "./WaypointVideos";
import { PhotosTab } from "./stopEditor/PhotosTab";
import { ScriptsTab } from "./stopEditor/ScriptsTab";
import { StopHeader } from "./stopEditor/StopHeader";
import { StopSidebar } from "./stopEditor/StopSidebar";
import { MAX_IMAGES, usePhotoActions } from "./stopEditor/usePhotoActions";
import { useStopScripts } from "./stopEditor/useStopScripts";
import { emitAppEvent } from "../../../utils/appEvents";

export function WaypointEditor({
  wpId,
  onClose,
}: {
  wpId: string;
  onClose: () => void;
}) {
  const { waypoints, settings, metadata, updateWaypoint } = useWorkspace();
  const { isRendering, setShowAppSettings } = useUI();

  const wp = waypoints.find((w) => w.id === wpId);
  const wpIndex = waypoints.findIndex((w) => w.id === wpId);

  const [activeTab, setActiveTab] = useState<"scripts" | "images" | "videos">("scripts");
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setIsCollapsed(false);
    setConfirmDelete(false);
  }, [wpId]);

  const main = mainStops(waypoints);
  const isStart = main[0]?.id === wpId;
  const isDest = main.length > 1 && main[main.length - 1]?.id === wpId;
  const routeDirections = settings.overview_style === "course" && !!metadata.directory_path;
  const scripts = useStopScripts(wpId, isStart, routeDirections);
  const photos = usePhotoActions(wpId);

  // A street view is only a photo card in the leg that passes it: just its name and photo here.
  const isStreetView = !!wp?.isStreetView;
  useEffect(() => {
    if (isStreetView) setActiveTab("images");
  }, [isStreetView, wp?.id]);

  if (!wp) return null;

  const wpImages = wp.images || [];
  const isEndpoint = isStart || isDest;
  const isStopBy = !!wp.isStopBy && !isEndpoint;
  const isLinked = !!wp.connectToRoute;
  const isClosed = !!wp.inaccessible && !isEndpoint;

  // The "Whole route first" type visits every stop-by: each is narrated, linked or not.
  const visited = !isClosed && (!isStopBy || isLinked || settings.overview_style === "course");

  return (
    <div className="absolute bottom-4 left-0 right-0 z-50 px-4 flex justify-center pointer-events-none">
      <div
        className={`relative flex flex-col bg-white dark:bg-zinc-900 rounded-xl border border-zinc-200 dark:border-white/10 shadow-[0_-8px_40px_-12px_rgba(0,0,0,0.35)] pointer-events-auto overflow-hidden select-none text-zinc-900 dark:text-zinc-100 animate-in fade-in slide-in-from-bottom-2 duration-200 ${
          isCollapsed ? "w-full max-w-sm" : "w-full max-w-4xl h-[min(27rem,52vh)]"
        }`}
      >
        {isRendering && (
          <div className="absolute inset-0 z-60 cursor-not-allowed bg-zinc-900/5 dark:bg-white/5" />
        )}

        <StopHeader
          wp={wp}
          wpIndex={wpIndex}
          isStart={isStart}
          isDest={isDest}
          isCollapsed={isCollapsed}
          setIsCollapsed={setIsCollapsed}
          onClose={onClose}
        />

        {!isCollapsed && isStopBy && !isClosed && !isStreetView && (
          <label className="flex items-center gap-2 px-4 h-10 border-b border-zinc-100 dark:border-white/5 shrink-0 text-[11px] text-zinc-600 dark:text-zinc-400">
            <span className="shrink-0">
              <Trans>Permit note</Trans>
            </span>
            <input
              type="text"
              value={wp.permitNote ?? ""}
              onChange={(e) => updateWaypoint(wp.id, { permitNote: e.target.value || undefined })}
              placeholder={t`Only if a permit is needed: what to get, and where`}
              className="flex-1 min-w-0 h-7 px-2 rounded-md bg-zinc-100 dark:bg-white/5 text-[13px] text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-2 focus:ring-navi/30"
            />
          </label>
        )}

        {!isCollapsed && (
          <div className="flex-1 min-h-0 flex">
            <div className="flex-1 min-w-0 flex flex-col">
              <div className="flex items-center gap-4 px-4 h-10 border-b border-zinc-100 dark:border-white/5 shrink-0">
                {(
                  [
                    ["scripts", t`Narration`, null],
                    ["images", t`Photos`, `${wpImages.length}/${MAX_IMAGES}`],
                    ["videos", t`Videos`, `${(wp.videos ?? []).length}/${MAX_VIDEOS}`],
                  ] as const
                ).filter(([id]) => !isStreetView || id === "images").map(([id, tabLabel, count]) => (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={activeTab === id}
                    onClick={() => setActiveTab(id)}
                    className={`relative h-full flex items-center gap-1.5 text-[12px] font-medium transition-colors ${
                      activeTab === id
                        ? "text-zinc-900 dark:text-zinc-100 after:absolute after:left-0 after:right-0 after:bottom-0 after:h-0.5 after:rounded-full after:bg-navi"
                        : "text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
                    }`}
                  >
                    {tabLabel}
                    {count && <span className="text-[11px] text-zinc-400 tabular-nums">{count}</span>}
                  </button>
                ))}

                {activeTab === "scripts" && (
                  <button
                    type="button"
                    onClick={() => {
                      setShowAppSettings(true);
                      setTimeout(
                        () =>
                          emitAppEvent("open-app-settings-tab", "tts_dictionary"),
                        50,
                      );
                    }}
                    aria-label={t`TTS Pronunciation Dictionary`}
                    className="group/tool relative ml-auto flex items-center justify-center w-6 h-6 rounded-md text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 dark:hover:text-zinc-100 dark:hover:bg-white/5 transition-colors"
                  >
                    <BookOpen className="w-3.5 h-3.5" />
                    <Tip align="end" label={t`TTS Pronunciation Dictionary`} />
                  </button>
                )}
              </div>

              <div className="flex-1 min-h-0 overflow-y-auto custom-scrollbar p-4">
                {activeTab === "scripts" ? (
                  <ScriptsTab
                    wp={wp}
                    isClosed={isClosed}
                    isDest={isDest}
                    isStreetView={isStreetView}
                    visited={visited}
                    routeDirections={routeDirections}
                    scripts={scripts}
                  />
                ) : activeTab === "videos" ? (
                  <WaypointVideos wp={wp} />
                ) : (
                  <PhotosTab wp={wp} photos={photos} />
                )}
              </div>
            </div>

            <StopSidebar wp={wp} isEndpoint={isEndpoint} confirmDelete={confirmDelete} setConfirmDelete={setConfirmDelete} />
          </div>
        )}
      </div>
    </div>
  );
}
