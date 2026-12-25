import { useRef, useSyncExternalStore } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { readTextFile } from "@tauri-apps/plugin-fs";
import { t } from "@lingui/core/macro";
import { useWorkspace } from "./useWorkspace";
import { useUI } from "./useUI";
import { refreshMedia } from "../features/editor/player";
import { probeDuration, toAbsoluteProjectPath } from "../services/fileSystem";
import { RegenKind, filesMadeSince, madeNote, RouteClip, StopNarration, legModes, livePlanModes, onlyNarration, refreshLeg, refreshRouteClip, refreshStopMedia, regenModes, routeClipModes, runRegen, withLegFiles, withOutroBurnedIn, withoutThemedOutroTitle } from "../services/stopRegen";
import { inSubCourse, mainStops } from "../utils/courses";
import { videoLookDefaults } from "../config/constants";
import { call } from "../services/backend";

// `leg`: a walking clip job's NN (02_waypoint_NN_*); `index` is then the stop it is listed under.
// "live": only its live plan. "record": its video again, for an export. "background": the next part of useBackgroundWork, never shown here.
type Job = { index: number | RouteClip; kind: RegenKind | "video" | "walk" | "live" | "record" | "background"; leg?: number; run: () => Promise<void> };

// One queue for the whole app: the sidecar runs one stage at a time (a new call kills the running one), so
// every "make again" from the stop editor or the timeline waits its turn here.
let current: Job | null = null;
const pending: Job[] = [];
const listeners = new Set<() => void>();
export type JobInfo = Pick<Job, "index" | "kind" | "leg">;
let snapshot = { busy: null as JobInfo | null, waiting: [] as JobInfo[] };
const asked = (j: Job | null) => !!j && j.kind !== "background";
const notify = () => {
  snapshot = {
    busy: current && asked(current) ? { index: current.index, kind: current.kind, leg: current.leg } : null,
    waiting: pending.filter(asked).map(({ index, kind, leg }) => ({ index, kind, leg })),
  };
  listeners.forEach((l) => l());
};
const subscribe = (l: () => void) => (listeners.add(l), () => void listeners.delete(l));

async function drain() {
  while ((current = pending.shift() ?? null)) {
    notify();
    await current.run();
  }
  notify();
}

/** Adds a job unless the same one is already running or waiting; returns whether it has to wait. */
export function enqueue(job: Job): boolean | null {
  const same = (j: Job | null) => asked(job) && !!j && j.index === job.index && j.kind === job.kind && j.leg === job.leg;
  if (same(current) || pending.some(same)) return null;
  const waits = !!current || pending.length > 0;
  const behind = asked(job) ? pending.findIndex((j) => !asked(j)) : -1;
  pending.splice(behind < 0 ? pending.length : behind, 0, job);
  notify();
  if (!current) void drain();
  return waits;
}

/** Whether something the user asked for waits its turn. */
export const someoneWaits = () => pending.some(asked);

/** Moves waiting job `i` up (-1) or down (+1) in the queue. */
export function moveQueued(i: number, delta: -1 | 1) {
  const j = i + delta;
  if (i < 0 || j < 0 || i >= pending.length || j >= pending.length) return;
  [pending[i], pending[j]] = [pending[j], pending[i]];
  notify();
}

/** Takes waiting job `i` out of the queue (the running one finishes). */
export function removeQueued(i: number) {
  if (i >= 0 && i < pending.length) pending.splice(i, 1);
  notify();
}

let stopRecord: (() => void) | null = null;
/** Ends recordWalks: its job alone, never another one that is running. */
export const stopRecording = () => stopRecord?.();

const plansTried = new Set<string>();

/** "Make again" for one stop's voice, subtitles or photo clip (stop editor and timeline editor), queued. */
export function useStopRegen() {
  const { waypoints, metadata, settings, saveProject, timeline, setTimeline } = useWorkspace();
  const { showToast, isRendering } = useUI();
  // busy.index: the stop, or the intro / overview clip; queued: requests waiting behind it.
  const { busy, waiting } = useSyncExternalStore(subscribe, () => snapshot);
  const liveTimeline = useRef(timeline);
  liveTimeline.current = timeline;

  /** What stop `index` has to make again; null when it can't be made again. */
  const stopInfo = (index: number) => {
    const wp = waypoints[index];
    // shortcut: a sub course stop is made only by a full Generate until the pipeline can address it by index.
    if (!wp || inSubCourse(wp) || !metadata.directory_path || wp.skipAssetGeneration || wp.isStub) return null;
    const main = mainStops(waypoints);
    const isEndpoint = index === 0 || (index === main.length - 1 && main.length > 1);
    const isStopBy = !!wp.isStopBy && !isEndpoint;
    // The "Whole route first" type visits every stop-by: each is narrated, linked or not.
    const visited = !isStopBy || !!wp.connectToRoute || settings.overview_style === "course";
    return {
      hasArrivalVoice: !!wp.arrivingNarration?.trim(),
      hasAttractionVoice: !!wp.attractionNarration?.trim() && visited,
      hasPhotos: (wp.images || []).length > 0,
    };
  };

  // Redo one stop's files through the single-stop CLI modes (one sidecar call at a time), then re-read them in the timeline.
  // `narration`: from a timeline clip, only the narration that clip plays. `pieces`: only those of its sentences (VoicePiecesDialog).
  const regenerate = (index: number, kind: RegenKind, narration: StopNarration | null = null, pieces?: number[]) => {
    const dir = metadata.directory_path;
    const info = stopInfo(index);
    const stop = info && onlyNarration(info, narration);
    if (!dir || !stop || isRendering) return;
    queue(index, kind, () => runStop(dir, index, kind, stop, pieces));
  };

  const queue = (index: number | RouteClip, kind: Job["kind"], run: () => Promise<void>, leg?: number) => {
    const waits = enqueue({ index, kind, leg, run });
    if (waits) showToast(t`Added to the queue. It starts when the one before it is done.`, "info");
  };

  const runStop = async (dir: string, index: number, kind: RegenKind, stop: NonNullable<ReturnType<typeof onlyNarration>>, pieces?: number[]) => {
    showToast(
      kind === "voice" ? t`Making the new voice for this stop. The first one can take a while.` : kind === "subtitles" ? t`Making the subtitles for this stop.` : t`Making the photo clip for this stop. This can take a few minutes.`,
      "info",
    );
    try {
      await saveProject();
      const since = Date.now();
      const { skipped, sentences } = await runRegen(`${dir}/job_config.json`, regenModes(kind, index, stop, pieces));
      const note = madeNote(await filesMadeSince(dir, since));
      refreshMedia();
      const next = await refreshStopMedia(liveTimeline.current, index, kind, {
        sentences,
        probe: async (rel, mediaKind) => probeDuration(convertFileSrc(await toAbsoluteProjectPath(rel, dir)), mediaKind, 0),
        readText: async (rel) => readTextFile(await toAbsoluteProjectPath(rel, dir)),
      });
      if (next) setTimeline(next);
      if (skipped) showToast(t`Nothing was made: ${skipped}`, "warning");
      else if (kind === "voice") showToast(stop.hasAttractionVoice ? t`The voice is ready. If its length changed, redo the photo clip so it fits.` + note : t`The voice is ready.` + note, "success");
      else showToast((kind === "subtitles" ? t`The subtitles are ready.` : t`The photo clip is ready.`) + note, "success");
    } catch (err: any) {
      const message = String(err?.message ?? err);
      if (/process was cancelled/i.test(message)) showToast(t`Stopped before it finished.`, "info");
      else showToast(t`Could not make that again: ${message}`, "error");
    }
  };

  // The intro or overview clip: its voice (the overview narration, both files) or its video.
  // `pieces`: only those sentences of its voice (VoicePiecesDialog).
  const regenerateClip = (clip: RouteClip, kind: "voice" | "video", pieces?: number[]) => {
    const dir = metadata.directory_path;
    if (!dir || isRendering) return;
    queue(clip, kind, () => runClip(dir, clip, kind, pieces));
  };

  const runClip = async (dir: string, clip: RouteClip, kind: "voice" | "video", pieces?: number[]) => {
    showToast(kind === "voice" ? t`Making the overview narration again.` : t`Making this clip again. This can take a few minutes.`, "info");
    try {
      await saveProject();
      const since = Date.now();
      const { skipped, sentences } = await runRegen(`${dir}/job_config.json`, routeClipModes(clip, kind, pieces));
      const note = madeNote(await filesMadeSince(dir, since));
      refreshMedia();
      const readText = async (rel: string) => readTextFile(await toAbsoluteProjectPath(rel, dir));
      const refreshed = await refreshRouteClip(liveTimeline.current, clip, kind, {
        sentences,
        probe: async (rel, mediaKind) => probeDuration(convertFileSrc(await toAbsoluteProjectPath(rel, dir)), mediaKind, 0),
        readText,
      });
      let next = clip === "outro" && (settings.outro_style ?? videoLookDefaults.outro_style) === "scrapbook" ? withOutroBurnedIn(refreshed ?? liveTimeline.current) ?? refreshed : refreshed;
      if (clip === "outro") next = (await withoutThemedOutroTitle(next ?? liveTimeline.current, readText)) ?? next;
      if (next) setTimeline(next);
      if (skipped) showToast(t`Nothing was made: ${skipped}`, "warning");
      else showToast((kind === "voice" ? t`The narration is ready. If its length changed, make the clip again so it fits.` : t`The clip is ready.`) + note, "success");
    } catch (err: any) {
      const message = String(err?.message ?? err);
      if (/process was cancelled/i.test(message)) showToast(t`Stopped before it finished.`, "info");
      else showToast(t`Could not make that again: ${message}`, "error");
    }
  };

  /** Makes a walk's video again and puts its clips' new names, lengths and voice starts in the timeline as it is then. */
  const recordLeg = async (dir: string, leg: number) => {
    const { videos } = await runRegen(`${dir}/job_config.json`, legModes(leg));
    refreshMedia();
    const named = withLegFiles(liveTimeline.current, leg, videos ?? []);
    const next = (await refreshLeg(named, leg, {
      probe: async (rel, mediaKind) => probeDuration(convertFileSrc(await toAbsoluteProjectPath(rel, dir)), mediaKind, 0),
      readText: async (rel) => readTextFile(await toAbsoluteProjectPath(rel, dir)),
    })) ?? named;
    if (next === liveTimeline.current) return;
    liveTimeline.current = next; // the next walk may come before the screen is drawn again
    setTimeline(next);
  };

  // A walking clip (02_waypoint_NN_*): `stop` is the stop it is listed under in the queue.
  const regenerateLeg = (leg: number, stop: number) => {
    const dir = metadata.directory_path;
    if (!dir || isRendering) return;
    queue(stop, "walk", async () => {
      showToast(t`Making the walking clip again. This can take a few minutes.`, "info");
      try {
        await saveProject();
        const since = Date.now();
        await recordLeg(dir, leg);
        showToast(t`The walking clip is ready.` + madeNote(await filesMadeSince(dir, since)), "success");
      } catch (err: any) {
        const message = String(err?.message ?? err);
        if (/process was cancelled/i.test(message)) showToast(t`Stopped before it finished.`, "info");
        else showToast(t`Could not make that again: ${message}`, "error");
      }
    }, leg);
  };

  /** The live plan of a walk whose video has another color; once, as some walks cannot have one. Its video is not touched. */
  const makeLive = (leg: number) => {
    const dir = metadata.directory_path;
    const tried = `${dir} ${leg}`;
    if (!dir || isRendering || plansTried.has(tried)) return;
    plansTried.add(tried);
    enqueue({
      index: Math.max(0, leg - 1), kind: "live", leg,
      run: async () => {
        try {
          await runRegen(`${dir}/job_config.json`, livePlanModes(leg));
        } catch (err: any) {
          if (/process was cancelled/i.test(String(err?.message ?? err))) plansTried.delete(tried);
          else console.warn("The walk's live plan was not made:", err);
        }
      },
    });
  };

  /** Records these walks again, one after the other, before an export. The project is saved already. `onStep` may throw to stop. */
  const recordWalks = async (legs: number[], onStep: (done: number, total: number) => void): Promise<void> => {
    const dir = metadata.directory_path;
    for (const [i, leg] of legs.entries()) {
      onStep(i, legs.length);
      await new Promise<void>((resolve, reject) => {
        const job: Job = {
          index: Math.max(0, leg - 1), kind: "record", leg,
          run: async () => {
            try {
              await recordLeg(dir!, leg);
              resolve();
            } catch (err) {
              reject(err);
            }
          },
        };
        stopRecord = () => {
          if (current === job) return void call("cancel_python_blueprint").catch(console.error);
          removeQueued(pending.indexOf(job));
          reject(new Error("Process was cancelled"));
        };
        enqueue(job);
      }).finally(() => (stopRecord = null));
    }
  };

  return { busy, waiting, regenerate, regenerateClip, regenerateLeg, makeLive, recordWalks, stopInfo };
}
