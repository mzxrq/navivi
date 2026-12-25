import type { ComponentType, MouseEvent, PointerEvent } from "react";
import { t } from "@lingui/core/macro";
import { Camera, Eye, EyeOff, FileAudio, Film, Layers, Mic, Music, RectangleEllipsis, Subtitles, Trash2, Type, Volume2, VolumeX } from "../../components/ui/icons";
import { openContextMenu } from "../../components/ui/menuItems";
import { Tip } from "../../components/ui/Tip";
import { CARD_TRACK } from "./cards";
import { laneOff, removeTrack, toggleLane, trackItemCount, type TimelineData } from "./model";

export const LANE_HEAD_W = 76;

const holdsCards = (timeline: TimelineData, track: number) => track === CARD_TRACK && !!timeline.overlays?.some((o) => o.card && (o.track ?? 0) === track);

/** What a lane is called: by what it holds, a second one of a kind with a number. */
export function laneName(timeline: TimelineData, lane: string): string {
  const [kind, n] = lane.split(":");
  const track = Number(n ?? 0);
  if (kind === "video" && holdsCards(timeline, track)) return t`Cards`;
  const names: Record<string, string> = {
    clips: t`Video`, voice: t({ message: "Voice", context: "timeline lane" }), music: t`Music`, credit: t`Photo credits`,
    text: t`Titles`, subtitle: t`Subtitles`, video: t`Custom`, audio: t`Added audio`,
  };
  const number = track + 1 - (kind === "video" && track > CARD_TRACK && holdsCards(timeline, CARD_TRACK) ? 1 : 0);
  return number > 1 ? `${names[kind]} ${number}` : names[kind];
}

const ICONS: Record<string, ComponentType<{ className?: string }>> = {
  clips: Film, voice: Mic, music: Music, credit: Camera, text: Type, subtitle: Subtitles, video: Layers, audio: FileAudio,
};
const cell = "group/tool relative w-[22px] h-[22px] shrink-0 flex items-center justify-center rounded-md transition-colors";

function Toggle({ off, label, icon: Icon, onClick }: { off: boolean; label: string; icon: ComponentType<{ className?: string }>; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className={`${cell} cursor-pointer ${off ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900" : "hover:bg-zinc-200/70 hover:text-zinc-800 dark:hover:bg-white/10 dark:hover:text-zinc-200"}`}
    >
      <Icon className="w-3.5 h-3.5" />
      <Tip label={label} align="start" />
    </button>
  );
}

interface LaneHeadProps {
  timeline: TimelineData;
  lane: string;
  hint?: string;
  commit: (t: TimelineData) => void;
  onDragStart: (e: PointerEvent) => void;
  onContextMenu?: (e: MouseEvent) => void;
  onDelete?: () => void;
  onRemoveClips: (ids: string[]) => void;
}

/** The start of a lane: its icon (drag it to move the lane), hide or mute, and delete while the pointer is over it. */
export function LaneHead({ timeline, lane, hint, commit, onDragStart, onContextMenu, onDelete, onRemoveClips }: LaneHeadProps) {
  const name = laneName(timeline, lane);
  const kind = lane.split(":")[0];
  const Icon = kind === "video" && holdsCards(timeline, Number(lane.split(":")[1])) ? RectangleEllipsis : ICONS[kind];
  const sound = lane === "clips" ? "clips:sound" : lane;
  const seen = !["voice", "music", "audio"].includes(kind);
  const heard = !seen || lane === "clips";
  const hidden = laneOff(timeline, lane);
  const muted = laneOff(timeline, sound);
  const count = trackItemCount(timeline, lane);
  const remove = () => {
    onDelete?.();
    if (lane === "clips") onRemoveClips(timeline.segments.map((s) => s.id));
    else commit(removeTrack(timeline, lane));
  };
  return (
    <div
      className="group/label sticky left-0 z-20 hover:z-40 focus-within:z-40 shrink-0 flex items-center gap-0.5 pl-1 cursor-ns-resize bg-panel text-zinc-500 dark:text-zinc-400"
      style={{ width: LANE_HEAD_W }}
      onPointerDown={onDragStart}
      onContextMenu={onContextMenu}
    >
      <span role="img" aria-label={name} className={cell}>
        <Icon className="w-3.5 h-3.5" />
        <Tip label={hint ? `${name} · ${hint}` : name} align="start" />
      </span>
      {seen && <Toggle off={hidden} label={hidden ? t`Show ${name}` : t`Hide ${name}`} icon={hidden ? EyeOff : Eye} onClick={() => commit(toggleLane(timeline, lane))} />}
      {heard && <Toggle off={muted} label={muted ? t`Unmute ${name}` : t`Mute ${name}`} icon={muted ? VolumeX : Volume2} onClick={() => commit(toggleLane(timeline, sound))} />}
      {/* The video lane stays when its clips are deleted, so empty it has nothing to delete. */}
      {(lane !== "clips" || count > 0) && (
        <button
          type="button"
          aria-label={t`Delete layer ${name}`}
          onClick={(e) => (count ? openContextMenu(e, [{ label: t`Delete ${name} and everything on it (${count})`, icon: Trash2, danger: true, onSelect: remove }]) : remove())}
          className={`${cell} cursor-pointer opacity-0 group-hover/label:opacity-100 focus-visible:opacity-100 bg-panel text-red-500 hover:bg-red-500/10 ${lane === "clips" ? "absolute left-1" : ""}`}
        >
          <Trash2 className="w-3.5 h-3.5" />
          <Tip label={t`Delete layer ${name}`} align="start" />
        </button>
      )}
    </div>
  );
}
