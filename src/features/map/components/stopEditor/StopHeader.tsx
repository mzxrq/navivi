import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useState } from "react";
import { ChevronDown, ChevronUp, Film, Loader2, LocateFixed, Mic, RotateCcw, Subtitles, X } from "../../../../components/ui/icons";
import { openContextMenu } from "../../../../components/ui/menuItems";
import { Switch } from "../../../../components/ui/Switch";
import { useStopRegen } from "../../../../hooks/useStopRegen";
import { useUI } from "../../../../hooks/useUI";
import { useWorkspace } from "../../../../hooks/useWorkspace";
import type { RegenKind } from "../../../../services/stopRegen";
import type { Waypoint } from "../../../../types";
import { inSubCourse } from "../../../../utils/courses";
import { placeNameOf } from "../../../../utils/placeName";
import { stopLabel } from "../../../../utils/stopLabel";

interface StopHeaderProps {
  wp: Waypoint;
  wpIndex: number;
  isStart: boolean;
  isDest: boolean;
  isCollapsed: boolean;
  setIsCollapsed: (on: boolean) => void;
  onClose: () => void;
}

export function StopHeader({ wp, wpIndex, isStart, isDest, isCollapsed, setIsCollapsed, onClose }: StopHeaderProps) {
  const { waypoints, updateWaypoint, metadata, settings } = useWorkspace();
  const { showToast, isRendering } = useUI();
  const { busy: regenBusy, regenerate: regenerateStop } = useStopRegen();
  const [isLocating, setIsLocating] = useState(false);

  const isEndpoint = isStart || isDest;
  const isStopBy = !!wp.isStopBy && !isEndpoint;
  const isLinked = !!wp.connectToRoute;
  const isClosed = !!wp.inaccessible && !isEndpoint;
  const wpImages = wp.images || [];
  const stopType = isClosed ? "closed" : isStopBy ? "stopby" : "stop";
  const label = isClosed ? "×" : stopLabel(waypoints, wpIndex);

  const hasArrivalVoice = !!wp.arrivingNarration?.trim();
  // The "Whole route first" type visits every stop-by: each is narrated, linked or not.
  const visited = !isClosed && (!isStopBy || isLinked || settings.overview_style === "course");
  const hasAttractionVoice = !!wp.attractionNarration?.trim() && (visited || isClosed);
  const canRegen = !!metadata.directory_path && !wp.skipAssetGeneration && !wp.isStub && !wp.isStreetView && !inSubCourse(wp);

  const regenerate = (kind: RegenKind) => regenerateStop(wpIndex, kind);

  const openRegenMenu = (e: React.MouseEvent<HTMLButtonElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    openContextMenu({ clientX: box.right - 170, clientY: box.bottom + 4 }, [
      { type: "label", label: t`Make again for this stop` },
      { label: t`Voice`, icon: Mic, disabled: !hasArrivalVoice && !hasAttractionVoice, onSelect: () => regenerate("voice") },
      { label: t`Subtitles`, icon: Subtitles, disabled: !hasArrivalVoice, onSelect: () => regenerate("subtitles") },
      { label: t`Photo clip`, icon: Film, disabled: wpImages.length === 0, onSelect: () => regenerate("photo") },
      {
        label: t`Voice and photo clip`,
        icon: RotateCcw,
        disabled: (!hasArrivalVoice && !hasAttractionVoice) || wpImages.length === 0,
        onSelect: () => (regenerate("voice"), regenerate("photo")),
      },
    ]);
  };

  const lookUpName = async () => {
    setIsLocating(true);
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/reverse?format=json&lat=${wp.lat}&lon=${wp.lng}`,
      );
      const data = await res.json();
      updateWaypoint(wp.id, {
        name: placeNameOf(data, t`Unknown Location`),
      });
    } catch {
      showToast(t`Couldn't look up a place name for this location.`, "error");
    } finally {
      setIsLocating(false);
    }
  };

  const badgeClass = isClosed
    ? "w-5 h-5 text-[11px] bg-red-500 text-white"
    : isStopBy
    ?"w-5 h-5 text-[9px] border border-dashed border-zinc-400 dark:border-zinc-600 text-zinc-500"
    : isEndpoint
      ? "w-6 h-6 text-[11px] bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
      : "w-6 h-6 text-[11px] bg-navi text-white";

  return (
    <div className="flex items-center gap-2 h-12 pl-3 pr-2 border-b border-zinc-100 dark:border-white/5 shrink-0">
      <span
        className={`rounded-full flex items-center justify-center font-semibold tabular-nums shrink-0 ${badgeClass}`}
      >
        {label}
      </span>

      {isCollapsed ? (
        <button
          type="button"
          onClick={() => setIsCollapsed(false)}
          className="flex-1 min-w-0 text-left text-[14px] font-semibold truncate px-1.5"
        >
          {wp.name}
        </button>
      ) : (
        <>
          <input
            type="text"
            value={wp.name}
            onChange={(e) => updateWaypoint(wp.id, { name: e.target.value })}
            placeholder={t`Location Name`}
            aria-label={t`Location Name`}
            className="flex-1 min-w-0 h-8 px-1.5 rounded-md bg-transparent text-[14px] font-semibold truncate hover:bg-zinc-100 dark:hover:bg-white/5 focus:bg-white dark:focus:bg-zinc-950 focus:outline-none focus:ring-2 focus:ring-navi/30 transition-colors"
          />
          <button
            type="button"
            onClick={lookUpName}
            disabled={isLocating}
            title={t`Get name from coordinate`}
            aria-label={t`Get name from coordinate`}
            className="p-1.5 rounded-md text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-100 dark:hover:bg-white/5 transition-colors disabled:animate-pulse"
          >
            <LocateFixed className="w-3.5 h-3.5" />
          </button>

          <div className="w-px h-5 bg-zinc-200 dark:bg-white/10 mx-1" />

          {isEndpoint ? (
            <span className="h-6 px-2 flex items-center rounded-md bg-zinc-100 dark:bg-white/5 text-[11px] font-medium text-zinc-600 dark:text-zinc-400 shrink-0">
              {isStart ? <Trans>Start</Trans> : <Trans>Destination</Trans>}
            </span>
          ) : (
            <div className="flex items-center rounded-md bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
              {[
                { type: "stop", label: t`Stop`, change: { isStopBy: false, inaccessible: undefined } },
                { type: "stopby", label: t`Stop-by`, change: { isStopBy: true, inaccessible: undefined } },
                {
                  type: "closed",
                  label: t`Closed`,
                  change: { isStopBy: true, connectToRoute: false, inaccessible: true },
                },
              ].map((option) => (
                <button
                  key={option.type}
                  type="button"
                  title={option.type === "closed" ? t`A place that can't be visited any more` : undefined}
                  onClick={() => updateWaypoint(wp.id, option.change)}
                  aria-pressed={stopType === option.type}
                  className={`h-6 px-2 rounded text-[11px] font-medium transition-colors ${
                    stopType === option.type
                      ? "bg-white dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 shadow-sm"
                      : "text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
          )}

          {isStopBy && !isClosed && (
            <label className="flex items-center gap-1.5 pl-2 text-[11px] text-zinc-600 dark:text-zinc-400 shrink-0">
              <Switch
                checked={isLinked}
                onChange={(v) => updateWaypoint(wp.id, { connectToRoute: v })}
                label={t`Connected to route`}
              />
              <span className="max-[1159px]:hidden">
                <Trans>On route</Trans>
              </span>
            </label>
          )}
        </>
      )}

      <div className="flex items-center shrink-0 ml-1">
        {!isCollapsed && canRegen && (
          <button
            type="button"
            onClick={openRegenMenu}
            disabled={isRendering}
            title={regenBusy?.index === wpIndex ? t`Making this stop again...` : t`Make this stop's files again`}
            aria-label={t`Make this stop's files again`}
            className="p-1.5 rounded-md text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-100 dark:hover:bg-white/5 transition-colors disabled:opacity-60"
          >
            {regenBusy?.index === wpIndex ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RotateCcw className="w-3.5 h-3.5" />}
          </button>
        )}
        <button
          type="button"
          onClick={() => setIsCollapsed(!isCollapsed)}
          title={isCollapsed ? t`Expand` : t`Collapse`}
          aria-label={isCollapsed ? t`Expand` : t`Collapse`}
          className="p-1.5 rounded-md text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-100 dark:hover:bg-white/5 transition-colors"
        >
          {isCollapsed ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
        <button
          type="button"
          onClick={onClose}
          title={t`Close`}
          aria-label={t`Close`}
          className="p-1.5 rounded-md text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-100 dark:hover:bg-white/5 transition-colors"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
