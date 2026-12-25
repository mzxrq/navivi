import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { t } from "@lingui/core/macro";
import { useWorkspace } from "./useWorkspace";
import { useUI } from "./useUI";
import { enqueue, someoneWaits, useStopRegen } from "./useStopRegen";
import { refreshMedia } from "../features/editor/player";
import { callSidecarUtility, makePart, type DraftReply } from "../services/sidecar";
import { call } from "../services/backend";
import { type DraftPart, type Job, type Lane, LANES, type PartGroup, type Stage, laneOf, nextInLane, partsOf, skippedJobs, stageOf, stepsOf, workLeft } from "../services/background";
import { newRun, type Progress, type Run } from "../services/progress";
import type { TimelineData } from "../features/editor/model";

const SETTLE_MS = 3000;
const MAP_SETTLE_MS = 30_000; // over the map the whole route is still being put together

type Remembered = { paused?: boolean; old?: Record<string, string>; again?: string[] };
const storeKey = (dir: string) => `navivi-background:${dir}`;
function remembered(dir: string): Remembered {
  try {
    return JSON.parse(localStorage.getItem(storeKey(dir)) ?? "{}") ?? {};
  } catch {
    return {};
  }
}

const fresh = (dir: string) => ({
  dir,
  jobs: [] as Job[],
  parts: [] as DraftPart[],
  current: {} as Partial<Record<Lane, string>>, // what each lane is making
  at: 0, // when Python looked up the list we have
  two: false,
  opened: false, // Video was opened: from then on what is made goes into its timeline
  started: false, // by the first save, the button or Video: from then on the work goes on, over the map too
  rolling: false, // over the map: this round of work has begun, a save does not hold it up
  paused: !!remembered(dir).paused,
  old: remembered(dir).old,
  again: remembered(dir).again ?? [], // asked for by the user although there is one
  failed: {} as Record<string, string>,
  errors: {} as Record<string, string>,
  unlisted: "", // why Python could not list the parts, the last time it was asked
  pageLayout: false,
  recordSeconds: {} as Record<string, number>,
  exportRates: null as Record<string, number> | null,
  measured: false,
});
let state = fresh("");
let ws: ReturnType<typeof useWorkspace>;
let ui: ReturnType<typeof useUI>;
let timeline: TimelineData | undefined;

let queued = false;
const busy: Record<Lane, boolean> = { voice: false, picture: false }; // also with a part of the project that was open before
let startMore: (() => void) | null = null; // while the queue has given the work its turn
let holds = 0;
let finishing: { resolve: () => void; reject: (error: Error) => void; run?: Run } | null = null;
let settle: ReturnType<typeof setTimeout> | undefined;
let quiet: ReturnType<typeof setTimeout> | undefined; // over the map: until the last save is a while ago
let looking: Promise<void> | null = null;
let looks = 0;
let ownSave = false; // the last save was made to list the parts: it is no news
let firstSave = false; // the button is saving a new project: its work starts at once
let taking: Promise<unknown> = Promise.resolve();
let voiceServerLeft = false;
let run: Run | null = null;

const listeners = new Set<() => void>();
const subscribe = (l: () => void) => (listeners.add(l), () => void listeners.delete(l));

const wanted = (old: Record<string, string>, failed: Record<string, string>) =>
  workLeft(state.jobs, { old, failed, again: state.again, skip: timeline ? skippedJobs(state.parts, timeline) : new Set() });
// An export wants everything up to date, also what an old project left waiting.
const left = () => wanted(finishing ? {} : state.old ?? {}, state.failed);

/** The next part of a lane; on a small PC there is one row for both. */
function upNext(lane: Lane, todo = left()): Job | undefined {
  if (state.two) return nextInLane(lane, state.jobs, todo);
  return todo[0] && laneOf(todo[0].kind) === lane ? todo[0] : undefined;
}

/** Between two parts it is the next one's, so the text does not blink. */
function stageNow(): Stage | null {
  const going = state.started && !quiet && (!state.paused || !!finishing);
  const id = LANES.map((lane) => state.current[lane] ?? (going ? upNext(lane)?.id : undefined)).find(Boolean) ?? (going ? left()[0]?.id : undefined);
  return id ? stageOf(state.jobs, left(), id) : null;
}

const view = () => ({
  jobs: state.jobs,
  parts: state.parts,
  current: LANES.flatMap((lane) => state.current[lane] ?? []),
  two: state.two,
  paused: state.paused,
  failed: state.failed,
  errors: state.errors,
  again: state.again,
  pageLayout: state.pageLayout,
  recordSeconds: state.recordSeconds,
  exportRates: state.exportRates,
  measured: state.measured,
  left: left(),
  /** What an export would make now: what is left, what failed and what an old project left waiting. */
  toExport: wanted({}, {}),
  unlisted: state.unlisted,
  listing: state.started && !quiet && !!looking && !state.jobs.length && !state.pageLayout,
  stage: stageNow(),
  pause,
  resume,
  retry,
});
let snapshot = view();
/** What the work is doing now, outside React. */
export const background = () => snapshot;

/** How far the work is, by the seconds its parts take; null when nothing is made. */
export const workProgress = (): Progress | null => (snapshot.stage ? (run ??= newRun()).at(stepsOf(snapshot.left, snapshot.two)) : null);

function changed() {
  if (!Object.keys(state.current).length && !left().length) {
    run = null; // the next edit starts a new round
    if (!waiting()) state.rolling = false;
  }
  snapshot = view();
  listeners.forEach((l) => l());
}

function remember() {
  try {
    localStorage.setItem(storeKey(state.dir), JSON.stringify({ paused: state.paused, old: state.old, again: state.again }));
  } catch (e) {
    console.warn("The state of the background work was not kept:", e);
  }
}

function pause() {
  state.paused = true;
  remember();
  pump();
}

function resume() {
  startNow();
  state.paused = false;
  remember();
  pump();
}

/** Tries a part that failed again; every one without an id. */
function retry(id?: string) {
  const without = (all: Record<string, string>) => Object.fromEntries(Object.entries(all).filter(([k]) => id !== undefined && k !== id));
  state.failed = without(state.failed);
  state.errors = without(state.errors);
  startNow();
  pump();
}

const isLocked = (stop: number) => !!ws.waypoints[stop]?.lockNarrationAudio;

/** Makes these kinds of parts again; what there is stays until the new one is ready. */
export const regenerateParts = (groups: PartGroup[]) => regenerateJobs(partsOf(state.jobs, groups, isLocked).map((j) => j.id));

export function regenerateJobs(asked: string[]) {
  state.again = [...new Set([...state.again, ...asked])];
  state.failed = Object.fromEntries(Object.entries(state.failed).filter(([id]) => !asked.includes(id)));
  resume();
}

/** The button: everything that is missing, out of date or failed, now. */
export function generateAll() {
  if (!state.dir) {
    if (firstSave) return;
    firstSave = true;
    return void ws.saveProject(undefined, undefined, undefined, false).catch(() => {
      firstSave = false;
      ui.showToast(t`Failed to save project.`, "error");
    });
  }
  state.old = {};
  state.failed = {};
  state.errors = {};
  stopSettling();
  void refreshWork();
  resume();
}

const waiting = () => !state.dir || !!looking || settle !== undefined;

/** What a lane can start now: a part, "idle" to stop the voice server, or nothing. */
function nextStep(lane: Lane): string | null {
  if (waiting() || busy[lane] || (!state.two && LANES.some((l) => busy[l]))) return null;
  const go = state.started && !quiet && !holds && (!state.paused || !!finishing);
  const next = go ? upNext(lane) : undefined;
  return lane === "voice" && voiceServerLeft && next?.kind !== "voice" ? "idle" : next?.id ?? null;
}

/** One turn in the queue: parts are made until none can start or the user asked for something, which goes before the next ones. */
const turn = () => new Promise<void>((resolve) => {
  startMore = () => {
    for (const lane of LANES) {
      const step = someoneWaits() ? null : nextStep(lane);
      if (!step) continue;
      busy[lane] = true;
      void runStep(step, lane).finally(() => {
        busy[lane] = false;
        startMore?.();
        changed();
      });
    }
    if (LANES.some((lane) => busy[lane])) return;
    startMore = null;
    resolve();
  };
  startMore();
});

function pump() {
  if (startMore) startMore();
  else if (!queued && LANES.some(nextStep)) {
    queued = true;
    enqueue({
      index: -1,
      kind: "background",
      run: () => turn().finally(() => {
        queued = false;
        pump();
      }),
    });
  }
  changed();
  if (finishing && !queued && !waiting() && !left().length) endFinish();
}

function endFinish() {
  const { resolve, reject } = finishing!;
  finishing = null;
  // Without an AI model no script is written; the overview is silent then. A part asked for again still has the one it had.
  const unmade = Object.keys(state.failed).find((id) => id !== "voice:script" && state.jobs.find((j) => j.id === id)?.state !== "ready");
  if (unmade) reject(new Error(state.errors[unmade]));
  else if (state.unlisted) reject(new Error(state.unlisted));
  else resolve();
}

async function runStep(id: string, lane: Lane) {
  const dir = state.dir;
  if (id === "idle") {
    voiceServerLeft = false;
    await makePart(dir, "idle").catch((e) => console.warn("The voice server was not stopped:", e));
    return;
  }
  const before = state.jobs.find((j) => j.id === id)!;
  const keep = before.kind === "voice" && upNext(lane, left().filter((j) => j.id !== id))?.kind === "voice";
  const seen = looks;
  state.current[lane] = id;
  if (before.kind === "voice") voiceServerLeft = keep;
  const round = (run ??= newRun());
  round.start(before);
  finishing?.run?.start(before);
  let made = false;
  const again = state.again.includes(id);
  changed();
  try {
    const reply = await makePart(dir, [id, again && "--force", keep && "--keep-server"].filter(Boolean).join(" "));
    if (state.dir !== dir) return;
    made = true;
    if (again) {
      state.again = state.again.filter((a) => a !== id);
      remember();
    }
    // The file has a script the app does not know: its next save would put the old text back.
    if (id === "voice:script" || id === "voice:overview") await ws.adoptRenderedOverview(dir);
    if (before.state !== "missing") refreshMedia(); // the same file name, another picture or voice
    // An edit was saved meanwhile: the answer may be older than what is on screen.
    if (looks !== seen) return void refreshWork();
    await take(dir, reply);
    const after = state.jobs.find((j) => j.id === id);
    if (after && after.state !== "ready" && after.key === before.key) fail(before, "Nothing was made.");
  } catch (e) {
    if (state.dir !== dir) return;
    const message = e instanceof Error ? e.message : String(e);
    if (/process was cancelled/i.test(message)) voiceServerLeft = false; // it went with the process
    else fail(before, message);
  } finally {
    round.end(made, id);
    finishing?.run?.end(made, id);
    if (state.dir === dir) delete state.current[lane];
  }
}

function fail(job: Job, message: string) {
  console.warn(`${job.id} could not be made:`, message);
  state.failed = { ...state.failed, [job.id]: job.key };
  state.errors = { ...state.errors, [job.id]: message };
}

/** One list after the other: two parts can be ready at the same moment. */
function take(dir: string, reply: DraftReply): Promise<void> {
  const mine = taking.then(() => adopt(dir, reply));
  taking = mine.catch(() => undefined);
  return mine;
}

async function adopt(dir: string, reply: DraftReply) {
  if (state.dir !== dir || (reply.at ?? Infinity) < state.at) return; // looked up before the one we have
  state.at = reply.at ?? 0;
  state.two = !!reply.two_at_once;
  state.unlisted = "";
  state.jobs = reply.jobs;
  state.parts = reply.parts;
  state.pageLayout = !!reply.page_layout;
  state.recordSeconds = reply.record_seconds ?? {};
  state.exportRates = reply.export_rates ?? null;
  state.measured = !!reply.measured;
  const still = (id: string) => reply.jobs.some((j) => j.id === id && (j.state !== "ready" || state.again.includes(id)) && j.key === state.failed[id]);
  state.failed = Object.fromEntries(Object.entries(state.failed).filter(([id]) => still(id)));
  state.errors = Object.fromEntries(Object.entries(state.errors).filter(([id]) => id in state.failed));
  if (!state.old) {
    state.old = Object.fromEntries(reply.jobs.filter((j) => j.state === "stale").map((j) => [j.id, j.key]));
    remember();
  }
  if (!state.opened || state.pageLayout) return;
  // Python's parts are changed while they are read, and are needed again as they came.
  const merged = await ws.mergeBackground(dir, structuredClone(reply.parts));
  if (merged && state.dir === dir) timeline = merged;
}

/** Saves and asks Python for the whole list again; asked while it is answering, it asks once more. */
export function refreshWork(): Promise<void> {
  looks++;
  looking ??= (async () => {
    let seen;
    do {
      seen = looks;
      const dir = state.dir;
      if (!dir) return;
      try {
        if (ws.isDirty) {
          ownSave = !state.opened;
          await ws.saveProject(undefined, undefined, undefined, false);
        }
        const reply = await callSidecarUtility<DraftReply>("draft_timeline", { job_config: `${dir}/job_config.json` });
        if (seen !== looks || state.dir !== dir) continue;
        if (reply.success) await take(dir, reply);
        else throw new Error(reply.error);
      } catch (e) {
        console.warn("The timeline's parts could not be listed:", e);
        ownSave = false;
        if (state.dir === dir) state.unlisted = e instanceof Error ? e.message : String(e);
      }
    } while (seen !== looks);
  })().finally(() => {
    looking = null;
    pump();
  });
  changed();
  return looking;
}

/** For an export that recorded walks: the timeline with their new files, before it is drawn. */
export async function relisted(): Promise<TimelineData> {
  await refreshWork();
  if (state.unlisted || !timeline) throw new Error(state.unlisted || "The recorded walks could not be listed.");
  return timeline;
}

function stopSettling() {
  clearTimeout(settle);
  settle = undefined;
}

function stopQuiet() {
  clearTimeout(quiet);
  quiet = undefined;
}

function startNow() {
  state.started = state.rolling = true;
  stopQuiet();
}

/** Over the map: once nothing was saved for a while. What is not saved then waits for its own save. */
function startSoon() {
  state.started = true;
  stopQuiet();
  const over = () => {
    if (ws.isDirty) return void (quiet = setTimeout(over, MAP_SETTLE_MS));
    startNow();
    pump();
  };
  quiet = setTimeout(over, MAP_SETTLE_MS);
}

/** For an export: makes what is still missing, also while paused, those that failed once more. Rejects when one cannot be made. `run` is told of each part. */
export async function finishWork(run?: Run): Promise<void> {
  if (!state.dir) return;
  state.opened = true;
  startNow();
  stopSettling();
  const done = new Promise<void>((resolve, reject) => (finishing = { resolve, reject, run }));
  for (const j of state.jobs) if (Object.values(state.current).includes(j.id)) run?.start(j);
  state.failed = {};
  state.errors = {};
  void refreshWork();
  return done;
}

/** Ends the wait of `finishWork`; the part that is being made is finished. */
export function stopWork() {
  finishing?.reject(new Error("Process was cancelled"));
  finishing = null;
  changed();
}

/** No new part starts until the returned function is called. */
export function holdWork(): () => void {
  holds++;
  let held = true;
  return () => {
    if (held) holds--;
    held = false;
    pump();
  };
}

const cancelPart = () => {
  if (Object.keys(state.current).length) void call("cancel_python_background").catch(console.error);
};

/** The voices, walks and clips the timeline lacks, made while the user goes on. Runs once, in App. */
export function useBackgroundWork() {
  ws = useWorkspace();
  ui = useUI();
  const { busy } = useStopRegen();
  const { waypoints, settings, metadata, routeSegments, isProjectLoading, savedAt, isDirty } = ws;
  const open = !isProjectLoading && ui.currentView === "editor";
  const dir = open ? metadata.directory_path ?? "" : "";
  const inVideo = ui.editorMode === "timeline";
  // By content: every save hands the metadata out anew.
  const content = useMemo(() => JSON.stringify([waypoints, settings, metadata, routeSegments]), [waypoints, settings, metadata, routeSegments]);

  useEffect(() => {
    timeline = ws.timeline;
    pump();
  }, [ws.timeline]);

  const wasOpen = useRef(false);
  useEffect(() => {
    const other = state.dir !== dir;
    if (other) {
      cancelPart();
      stopSettling();
      stopQuiet();
      stopWork();
      state = fresh(dir);
      ownSave = false;
      // The project on screen got a folder: its first save, or Save As.
      if (dir && wasOpen.current) firstSave ? startNow() : startSoon();
      firstSave = false;
      changed();
    }
    if (!dir) return;
    if (inVideo && !state.opened) {
      state.opened = true;
      startNow();
      stopSettling();
      void refreshWork();
    } else if (other || !state.old) void refreshWork(); // before anything is edited: what is out of date now stays as it is
  }, [dir, inVideo]);
  useEffect(() => void (wasOpen.current = open));

  const last = useRef({ dir, content });
  useEffect(() => {
    const was = last.current;
    last.current = { dir, content };
    if (!dir || was.dir !== dir || was.content === content) return;
    if (!state.opened) return; // listing saves first: before Video is opened it waits for the user's own save or auto-save
    stopSettling();
    settle = setTimeout(() => {
      settle = undefined;
      void refreshWork();
    }, SETTLE_MS);
  }, [dir, content]);

  const lastSave = useRef({ dir, savedAt });
  useEffect(() => {
    const was = lastSave.current;
    lastSave.current = { dir, savedAt };
    if (dir && was.dir === dir && was.savedAt !== savedAt && !state.opened) {
      if (ownSave) return void (ownSave = false);
      if (isDirty) return;
      if (!state.rolling) startSoon();
      void refreshWork();
    }
  }, [dir, savedAt]);

  // "Regenerate" made something: what depends on it may be out of date now.
  const regenerating = !!busy;
  useEffect(() => {
    if (regenerating) return () => void refreshWork();
  }, [regenerating]);

  return useBackground();
}

/** The same work, watched from any screen. */
export const useBackground = () => useSyncExternalStore(subscribe, background);

/** `workProgress`, looked at again every second. */
export function useWorkProgress(): Progress | null {
  const making = !!useBackground().stage;
  const [, tick] = useState(0);
  useEffect(() => {
    if (!making) return;
    const id = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [making]);
  return workProgress();
}
