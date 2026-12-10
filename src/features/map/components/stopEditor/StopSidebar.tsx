import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { convertFileSrc } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { MapPin, Sparkles, Trash2 } from "../../../../components/ui/icons";
import { Segmented } from "../../../../components/ui/Segmented";
import { Switch } from "../../../../components/ui/Switch";
import { useUI } from "../../../../hooks/useUI";
import { useWorkspace } from "../../../../hooks/useWorkspace";
import type { Waypoint } from "../../../../types";

function OptionRow({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <div className="flex-1 min-w-0">
        <p className="text-[12px] font-medium text-zinc-800 dark:text-zinc-200">{title}</p>
        <p className="text-[11px] text-zinc-500 leading-snug">{description}</p>
      </div>
      <div className="pt-0.5">{children}</div>
    </div>
  );
}

interface StopSidebarProps {
  wp: Waypoint;
  isEndpoint: boolean;
  confirmDelete: boolean;
  setConfirmDelete: (on: boolean) => void;
}

export function StopSidebar({ wp, isEndpoint, confirmDelete, setConfirmDelete }: StopSidebarProps) {
  const { waypoints, setWaypoints, updateWaypoint, setIsDirty, setActiveWaypointId } = useWorkspace();
  const { markedWaypointIds } = useUI();
  const isMarkedForRegen = markedWaypointIds?.includes(wp.id);
  const isStreetView = !!wp.isStreetView;

  const removeWaypoint = () => {
    setWaypoints(waypoints.filter((w) => w.id !== wp.id));
    setIsDirty(true);
    setActiveWaypointId(null);
  };

  return (
    <aside className="w-60 max-[1159px]:w-48 shrink-0 border-l border-zinc-100 dark:border-white/5 bg-zinc-50/60 dark:bg-white/1.5 flex flex-col overflow-y-auto custom-scrollbar">
      {isStreetView ? (
        <div className="p-4 space-y-2 text-[11px] leading-relaxed text-zinc-500">
          <p>
            <Trans>A street view is a photo card in the walk that passes it, to show the way. Only its first photo is used.</Trans>
          </p>
          <p>
            <Trans>In the next stop's arriving script, these cues set when the card pops in and when it goes:</Trans>{" "}
            <code className="text-zinc-700 dark:text-zinc-300">{"{view} … {/view}"}</code>.{" "}
            <Trans>Without them it shows briefly as the walker passes.</Trans>
          </p>
          <p>
            <code className="text-zinc-700 dark:text-zinc-300">{"{view wait}"}</code>{" "}
            <Trans>in place of the opening cue also stops the walker at the street view until the card goes.</Trans>
          </p>
          <p>
            <code className="text-zinc-700 dark:text-zinc-300">{"{view:name}"}</code>{" / "}
            <code className="text-zinc-700 dark:text-zinc-300">{"{view wait:name}"}</code>{" "}
            <Trans>pick the street view with that name instead of the next one passed.</Trans>
          </p>
        </div>
      ) : (
      <div className="p-4 space-y-4 flex-1">
        {isMarkedForRegen && (
          <div className="p-2.5 rounded-md bg-amber-500/10 border border-amber-500/25 flex items-start gap-2">
            <Sparkles className="w-3.5 h-3.5 text-amber-500 shrink-0 mt-0.5" />
            <span className="text-[11px] text-amber-800 dark:text-amber-300 leading-snug">
              <Trans>
                Marked for Regeneration: Edit image, narration, or route mode, then click Resume
                Generation
              </Trans>
            </span>
          </div>
        )}

        <OptionRow
          title={t`Skip in Video Export`}
          description={
            isEndpoint
              ? t`The start and destination are always included.`
              : t`Skips this location during video generation`
          }
        >
          <Switch
            checked={!!wp.skipAssetGeneration}
            disabled={isEndpoint}
            onChange={(v) => updateWaypoint(wp.id, { skipAssetGeneration: v })}
            label={t`Skip in Video Export`}
          />
        </OptionRow>

        <OptionRow
          title={t`Lock Narration Audio`}
          description={t`Keeps this stop's current voice take. The pipeline never re-records it, even on a forced regenerate.`}
        >
          <Switch
            checked={!!wp.lockNarrationAudio}
            onChange={(v) => updateWaypoint(wp.id, { lockNarrationAudio: v })}
            label={t`Lock Narration Audio`}
          />
        </OptionRow>

        <OptionRow
          title={t`Pause at Location`}
          description={t`In the overview, the marker waits here while the narration describes this place. Off: it walks on.`}
        >
          <Switch
            checked={wp.pauseAtWaypoint !== false /* the video's default: on */}
            onChange={(v) => updateWaypoint(wp.id, { pauseAtWaypoint: v })}
            label={t`Pause at Location`}
          />
        </OptionRow>

        {!!wp.images?.length && (
          <OptionRow title={t`Photo card`} description={t`The look of this stop's photo card on the overview: boxed keeps a caption, full photo fills the card. At the end of a leg the photo opens full screen either way.`}>
            <Segmented<"pip" | "cover">
              compact
              value={wp.imageDisplay === "cover" ? "cover" : "pip"}
              onChange={(v) => updateWaypoint(wp.id, { imageDisplay: v })}
              options={[
                { id: "pip", label: t`Boxed` },
                { id: "cover", label: t`Full photo` },
              ]}
            />
          </OptionRow>
        )}

        <OptionRow title={t`Describe in the overview`} description={t`Off keeps this stop out of the overview narration.`}>
          <Switch
            checked={wp.overviewHighlight !== false}
            onChange={(v) => updateWaypoint(wp.id, { overviewHighlight: v ? undefined : false })}
            label={t`Describe in the overview`}
          />
        </OptionRow>

        <div>
          <p className="text-[12px] font-medium text-zinc-800 dark:text-zinc-200 mb-1.5">
            <Trans>Custom Marker</Trans>
          </p>
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-md border border-zinc-200 dark:border-white/10 bg-white dark:bg-zinc-950 flex items-center justify-center shrink-0 overflow-hidden">
              {wp.customMarker ? (
                <img src={convertFileSrc(wp.customMarker)} alt="" className="w-6 h-6 object-contain" />
              ) : (
                <MapPin className="w-4 h-4 text-zinc-300 dark:text-zinc-600" />
              )}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[11px] text-zinc-500 truncate" title={wp.customMarker || ""}>
                {wp.customMarker ? wp.customMarker.split(/[\\/]/).pop() : t`Default pin`}
              </p>
              <div className="flex items-center gap-1 -ml-1.5">
                <button
                  type="button"
                  onClick={async () => {
                    const selected = await open({
                      multiple: false,
                      filters: [{ name: "Images", extensions: ["svg", "png", "jpg", "jpeg"] }],
                    });
                    if (selected && typeof selected === "string") {
                      updateWaypoint(wp.id, { customMarker: selected });
                    }
                  }}
                  className="h-6 px-1.5 rounded-md text-[11px] font-medium text-navi hover:bg-navi/10 transition-colors"
                >
                  <Trans>Choose…</Trans>
                </button>
                {wp.customMarker && (
                  <button
                    type="button"
                    onClick={() => updateWaypoint(wp.id, { customMarker: undefined })}
                    className="h-6 px-1.5 rounded-md text-[11px] font-medium text-zinc-500 hover:bg-zinc-200/60 dark:hover:bg-white/5 transition-colors"
                  >
                    <Trans>Reset</Trans>
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
      )}

      <div className="p-3 border-t border-zinc-100 dark:border-white/5 mt-auto">
        {confirmDelete ? (
          <div className="flex items-center gap-1.5">
            <span className="flex-1 text-[11px] text-zinc-600 dark:text-zinc-400">
              <Trans>Delete this stop?</Trans>
            </span>
            <button
              type="button"
              onClick={() => setConfirmDelete(false)}
              className="h-7 px-2 rounded-md text-[11px] font-medium text-zinc-600 dark:text-zinc-400 hover:bg-zinc-200/60 dark:hover:bg-white/5"
            >
              <Trans>Cancel</Trans>
            </button>
            <button
              type="button"
              onClick={removeWaypoint}
              className="h-7 px-2.5 rounded-md text-[11px] font-semibold text-white bg-red-500 hover:bg-red-600"
            >
              <Trans>Delete</Trans>
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setConfirmDelete(true)}
            className="w-full h-7 flex items-center gap-1.5 px-2 rounded-md text-[12px] font-medium text-red-500 hover:bg-red-500/10 transition-colors"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <Trans>Delete stop</Trans>
          </button>
        )}
      </div>
    </aside>
  );
}
