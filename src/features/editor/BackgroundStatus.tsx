import { useEffect, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Loader2 } from "../../components/ui/icons";
import { useBackground, useWorkProgress } from "../../hooks/useBackgroundWork";
import { useUI } from "../../hooks/useUI";
import { useWorkspace } from "../../hooks/useWorkspace";
import { doingOf, type Stage } from "../../services/background";
import { fileIsStop, stopIndexOf } from "../../services/stopRegen";
import { isPending, segmentAt, sourceOf, type PlacedSegment, type Segment } from "./model";
import { mediaUrl, usePlayerTime } from "./player";
import { walkOf, type LiveWalk } from "./live/livePage";
import type { Waypoint } from "../../types";

const READY_MS = 5000;

export function stageText({ kind, done, total }: Stage): string {
  switch (kind) {
    case "voice":
      return t`Generating voices: ${done} of ${total}`;
    case "walk":
      return t`Generating walks: ${done} of ${total}`;
    case "clip":
      return t`Generating photo clips: ${done} of ${total}`;
    case "overview":
      return t`Generating the overview`;
    case "ending":
      return t`Generating the ending`;
    default:
      return t`Generating`;
  }
}

const tryAgain = () => t({ message: "Try again", context: "background work" });
const textButton = "h-8 px-2.5 rounded-lg text-[12px] font-medium text-zinc-600 dark:text-zinc-300 hover:bg-raised transition-colors";

/** In the editor's bar: what is being made for the timeline, how far it is, and Pause. */
export function BackgroundStatus() {
  const work = useBackground();
  const progress = useWorkProgress();
  const { isRendering } = useUI();
  const [ready, setReady] = useState(false);
  const worked = useRef(false);
  const making = !!work.stage;
  const failed = Object.keys(work.failed);
  const finished = !making && !work.left.length && !failed.length;

  useEffect(() => {
    if (making) worked.current = true;
    if (!finished || !worked.current) return setReady(false);
    worked.current = false;
    setReady(true);
    const id = window.setTimeout(() => setReady(false), READY_MS);
    return () => window.clearTimeout(id);
  }, [making, finished]);

  if (isRendering) return null;
  const stage = work.stage;
  const paused = work.paused && work.left.length > 0;
  if (!stage && !paused && !failed.length && !ready && !work.listing) return null;
  const part = progress?.percent ?? 0;
  return (
    <div className="flex items-center gap-2 ml-3 text-[12px] text-zinc-500 dark:text-zinc-400 tabular-nums whitespace-nowrap">
      {stage || paused || work.listing || !failed.length ? (
        <span role="status">{stage ? stageText(stage) : paused ? t`Paused` : work.listing ? t`Generating` : t`Everything is ready`}</span>
      ) : (
        <span role="status" title={work.errors[failed[0]]}>{t`Could not generate this`}</span>
      )}
      {stage && (
        <div className="w-24 h-1 rounded-full bg-zinc-200 dark:bg-white/10 overflow-hidden" role="progressbar" aria-label={stageText(stage)} aria-valuemin={0} aria-valuemax={100} aria-valuenow={part}>
          <div className="h-full bg-navi transition-[width] duration-300" style={{ width: `${part}%` }} />
        </div>
      )}
      {failed.length > 0 && !stage && (
        <button type="button" onClick={() => work.retry()} className={textButton}>{tryAgain()}</button>
      )}
      {(stage || paused) && (
        <button type="button" onClick={work.paused ? work.resume : work.pause} className={textButton}>{work.paused ? t`Resume` : t`Pause`}</button>
      )}
    </div>
  );
}

/** The photo that stands for a clip until it is made: its stop's, or the one its walk leads to. */
export function standIn(seg: Segment, waypoints: Waypoint[]): string | undefined {
  const index = stopIndexOf({ video: sourceOf(seg) });
  const file = sourceOf(seg).split(/[\\/]/).pop()!.replace(/\.[^.]+$/, "");
  return (index === null ? waypoints.find((w) => fileIsStop(file, w)) : waypoints[index])?.images?.[0];
}

/** Over the video: the picture of a clip that has no file yet, and what is being done to the clip under the playhead. */
export function PartCover({ placed, walks, projectDir }: { placed: PlacedSegment[]; walks: LiveWalk[]; projectDir: string }) {
  const time = usePlayerTime();
  const work = useBackground();
  const { waypoints } = useWorkspace();
  const seg = segmentAt(placed, time)?.seg;
  if (!seg) return null;
  const pending = isPending(seg);
  const { video, failed } = doingOf(work, seg);
  const photo = pending ? standIn(seg, waypoints) : undefined;
  // A walk with a plan says so itself (LiveWalks).
  const label = failed.length ? t`Could not generate this` : pending ? !walkOf(walks, seg) && (work.paused && video !== "making" ? t`Waiting` : t`Generating`) : video === "making" && t`Generating`;
  return (
    <>
      {pending && (
        <div className="absolute inset-0 bg-zinc-900">
          {photo && <img src={mediaUrl(projectDir, photo)} alt="" className="w-full h-full object-contain" />}
        </div>
      )}
      {label && (
        <div className={`absolute inset-0 flex pointer-events-none ${pending ? "items-center justify-center" : "items-start justify-end p-3"}`} style={{ zIndex: 3 }}>
          <span className="flex items-center gap-2 max-w-[80%] rounded-lg bg-black/70 px-3 py-2 text-[13px] text-white">
            {!failed.length && !work.paused && <Loader2 className="w-4 h-4 animate-spin" />}
            <span role="status" title={work.errors[failed[0]]}>{label}</span>
            {failed.length > 0 && (
              <button type="button" onClick={() => failed.forEach((id) => work.retry(id))} className="pointer-events-auto rounded-md px-2 py-0.5 font-medium bg-white/15 hover:bg-white/25">{tryAgain()}</button>
            )}
          </span>
        </div>
      )}
    </>
  );
}
