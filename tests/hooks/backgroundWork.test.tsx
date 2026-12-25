// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({
  ws: {} as any, ui: {} as any,
  draft: vi.fn(), make: vi.fn(), cancel: vi.fn(async () => ""), log: [] as string[],
}));
vi.mock("../../src/hooks/useWorkspace", () => ({ useWorkspace: () => m.ws }));
vi.mock("../../src/hooks/useUI", () => ({ useUI: () => m.ui }));
vi.mock("../../src/services/sidecar", async (original) => ({ ...(await original<object>()), callSidecarUtility: (mode: string, input: unknown) => m.draft(mode, input) }));
vi.mock("../../src/services/backend", () => ({
  call: (name: string, args: { payload: string }) => (name === "run_python_background" ? m.make(args.payload) : m.cancel()),
}));

import { background, finishWork, generateAll, regenerateParts, holdWork, refreshWork, relisted, stopWork, useBackgroundWork, workProgress } from "../../src/hooks/useBackgroundWork";
import { enqueue } from "../../src/hooks/useStopRegen";
import { emptyTimeline } from "../../src/features/editor/model";
import { newRun } from "../../src/services/progress";

i18n.loadAndActivate({ locale: "en", messages: {} });

type State = "missing" | "stale" | "ready";
let world: Record<string, { state: State; key: string; seconds?: number }>;
const reply = () => ({ success: true, at: ++clock, two_at_once: two, parts: [], jobs: Object.entries(world).map(([id, j]) => ({ id, kind: id.split(":")[0], ...j })) });
const need = (...ids: string[]) => (world = Object.fromEntries(ids.map((id) => [id, { state: "missing" as State, key: "k" }])));
let finish: Record<string, (error?: string) => void>;
let n = 0;
let two = false; // the PC has room for two parts at once
let clock = 0;

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(console, "warn").mockImplementation(() => undefined);
  localStorage.clear();
  finish = {};
  two = false;
  m.log = [];
  m.ws = {
    metadata: { directory_path: `C:/p${n++}` }, waypoints: [], settings: {}, timeline: emptyTimeline(), isDirty: false, isProjectLoading: false,
    saveProject: vi.fn(async () => { m.log.push("save"); m.ws.isDirty = false; }), mergeBackground: vi.fn(async () => m.ws.timeline),
    adoptRenderedOverview: vi.fn(async () => undefined),
  };
  m.ui = { currentView: "editor", editorMode: "timeline", isRendering: false, showToast: vi.fn() };
  m.draft.mockReset().mockImplementation(async () => reply());
  m.cancel.mockClear();
  m.make.mockReset().mockImplementation((payload: string) => new Promise((resolve, reject) => {
    const id = payload.split(" ")[1];
    m.log.push(payload);
    finish[id] = (error) => {
      if (error) return reject(error);
      if (world[id]) world[id].state = "ready";
      resolve(JSON.stringify(reply()));
    };
  }));
});

// The work outlives a screen: end what a test left running.
afterEach(async () => {
  act(() => background().pause());
  for (let i = 0; i < 3; i++) {
    Object.values(finish).forEach((end) => end("Process was cancelled"));
    await tick(5000);
  }
  cleanup();
});

const tick = (ms = 0) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
async function open() {
  const hook = renderHook(() => useBackgroundWork());
  await tick();
  return { ...hook, again: async () => { hook.rerender(); await tick(); } };
}
const done = async (id: string, error?: string) => { finish[id](error); await tick(); };
const made = () => m.log.filter((l) => l.startsWith("make"));

it("makes the parts one after the other, and keeps the voice server for the next voice only", async () => {
  need("voice:leg:1", "voice:leg:2", "clip:0");
  await open();
  expect(made()).toEqual(["make voice:leg:1 --keep-server"]);
  await done("voice:leg:1");
  await done("voice:leg:2");
  await done("clip:0");
  expect(made()).toEqual(["make voice:leg:1 --keep-server", "make voice:leg:2", "make clip:0"]);
  expect(m.ws.mergeBackground).toHaveBeenCalledTimes(4);
  expect(background().current).toEqual([]);
});

it("makes a voice and a picture at the same time, each picture after its own voice", async () => {
  two = true;
  need("voice:leg:1", "voice:leg:2", "walk:1", "walk:2", "clip:0");
  await open();
  expect(made()).toEqual(["make voice:leg:1 --keep-server"]);
  await done("voice:leg:1");
  expect(made().slice(1)).toEqual(["make voice:leg:2", "make walk:1"]);
  expect(background().current).toEqual(["voice:leg:2", "walk:1"]);
  expect(background().stage?.kind).toBe("voice");
  await done("walk:1");
  expect(made()).toHaveLength(3); // the second walk waits for its voice
  await done("voice:leg:2");
  expect(made().slice(3)).toEqual(["make clip:0", "make walk:2"]);
  await done("clip:0");
  expect(background().stage?.kind).toBe("walk");
  await done("walk:2");
  expect(background().left).toEqual([]);
  expect(background().current).toEqual([]);
});

it("a list that was looked up before a newer one does not undo it", async () => {
  two = true;
  need("clip:0", "outro");
  let late = "";
  m.make.mockImplementation((payload: string) => new Promise((resolve) => {
    const id = payload.split(" ")[1];
    m.log.push(payload);
    finish[id] = () => { world[id].state = "ready"; resolve(id === "clip:0" ? late : JSON.stringify(reply())); };
  }));
  await open();
  world["clip:0"].state = "ready";
  late = JSON.stringify(reply()); // clip:0 looked while the outro was still being made
  await done("outro");
  await done("clip:0");
  expect(made()).toEqual(["make clip:0", "make outro"]);
  expect(background().left).toEqual([]);
  expect(background().failed).toEqual({});
});

it("what the user asks for waits for both parts, then goes before the next ones", async () => {
  two = true;
  need("clip:0", "clip:1", "outro", "overview");
  await open();
  act(() => void enqueue({ index: 3, kind: "photo", run: async () => void m.log.push("asked") }));
  await done("clip:0");
  expect(m.log.filter((l) => l !== "save")).toEqual(["make clip:0", "make outro"]);
  await done("outro");
  await tick();
  expect(m.log.filter((l) => l !== "save")).toEqual(["make clip:0", "make outro", "asked", "make clip:1", "make overview"]);
});

it("one failing does not stop the other, and an export waits for both", async () => {
  two = true;
  need("clip:0", "outro");
  await open();
  const over = vi.fn();
  void finishWork().catch(over);
  await tick();
  await done("outro", "No map");
  expect(over).not.toHaveBeenCalled(); // the clip is still being made
  await done("clip:0");
  expect(over.mock.calls[0][0].message).toBe("No map");
  const finished = vi.fn();
  void finishWork().then(finished);
  await tick();
  await done("outro");
  expect(finished).toHaveBeenCalled();
});

it("Pause lets both parts finish and starts no other", async () => {
  two = true;
  need("clip:0", "clip:1", "outro", "overview");
  await open();
  act(() => background().pause());
  await done("clip:0");
  await done("outro");
  expect(made()).toHaveLength(2);
  act(() => background().resume());
  await tick();
  expect(made()).toHaveLength(4);
});

it("the time left is that of the longer lane", async () => {
  two = true;
  world = { "clip:0": { state: "missing", key: "k", seconds: 20 }, outro: { state: "missing", key: "k", seconds: 60 } };
  await open();
  await tick(10_000);
  expect(workProgress()).toEqual({ percent: 25, left: 50 });
});

it("over the map it starts by itself once a save is half a minute old, not before the first one", async () => {
  need("clip:0", "clip:1");
  world["clip:1"].state = "stale"; // out of date since before: waits for the button or an export
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws.savedAt = 1;
  const { again } = await open();
  await tick(60_000);
  expect(made()).toEqual([]);
  const save = async (savedAt: number, isDirty = false) => { m.ws = { ...m.ws, savedAt, isDirty }; await again(); };
  await save(2);
  await tick(20_000);
  await save(3); // still typing
  await tick(20_000);
  expect(made()).toEqual([]);
  await tick(11_000);
  expect(made()).toEqual(["make clip:0"]);
  expect(m.ws.mergeBackground).not.toHaveBeenCalled(); // the timeline is Video's
  await done("clip:0");
  expect(made()).toHaveLength(1);
});

it("over the map nothing starts in the middle of an edit, nor while paused", async () => {
  need("clip:0");
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws.savedAt = 1;
  const { again } = await open();
  m.ws = { ...m.ws, savedAt: 2 };
  await again();
  m.ws = { ...m.ws, isDirty: true };
  await again();
  await tick(40_000);
  expect(made()).toEqual([]);
  act(() => background().pause());
  m.ws = { ...m.ws, savedAt: 3, isDirty: false };
  await again();
  await tick(40_000);
  expect(made()).toEqual([]);
});

it("the button makes everything at once from the map: what is missing, out of date or failed", async () => {
  need("clip:0", "clip:1", "clip:2");
  world["clip:1"].state = "stale";
  world["clip:2"].state = "ready";
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws.isDirty = true;
  await open();
  act(() => background().pause());
  act(() => generateAll());
  await tick();
  expect(m.log).toEqual(["save", "make clip:0"]);
  expect(background().paused).toBe(false);
  await done("clip:0", "No memory");
  await done("clip:1");
  act(() => generateAll());
  await tick();
  expect(made()).toEqual(["make clip:0", "make clip:1", "make clip:0"]);
});

it("over the map the button does not wait for the save it makes, and work that began goes on over later saves", async () => {
  need("clip:0", "clip:1");
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws = { ...m.ws, savedAt: 1, isDirty: true };
  const { again } = await open();
  m.ws.saveProject.mockImplementation(async () => { m.ws = { ...m.ws, savedAt: 2, isDirty: false }; });
  const listed = m.draft.mock.calls.length;
  act(() => generateAll());
  await again();
  expect(made()).toEqual(["make clip:0"]);
  expect(m.draft).toHaveBeenCalledTimes(listed + 1); // its own save is no news
  m.ws = { ...m.ws, savedAt: 3 };
  await again();
  await done("clip:0");
  await tick();
  expect(made()).toEqual(["make clip:0", "make clip:1"]);
  await done("clip:1");
  need("clip:2");
  m.ws = { ...m.ws, savedAt: 4 };
  await again();
  await tick(20_000);
  expect(made()).toHaveLength(2); // a new round waits again
  await tick(11_000);
  expect(made()).toHaveLength(3);
});

const unsaved = () => {
  need("clip:0");
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws = { ...m.ws, metadata: {}, savedAt: null, isDirty: true };
};
const firstSave = () => (m.ws = { ...m.ws, metadata: { directory_path: "C:/new" + n++ }, savedAt: 1, isDirty: false });

it("a new project's first save starts the work by itself after a while", async () => {
  unsaved();
  const { again } = await open();
  await tick(60_000);
  expect(m.log).toEqual([]);
  firstSave();
  await again();
  await tick(20_000);
  expect(made()).toEqual([]);
  await tick(11_000);
  expect(made()).toEqual(["make clip:0"]);
});

it("the button saves a new project first and then starts at once; a save that fails is told", async () => {
  unsaved();
  const { again } = await open();
  m.ws.saveProject.mockImplementation(async () => { throw new Error("disk full"); });
  act(() => generateAll());
  await tick();
  expect(m.ui.showToast).toHaveBeenCalledWith(expect.any(String), "error");
  m.ws.saveProject.mockReset().mockImplementation(async () => void firstSave());
  act(() => { generateAll(); generateAll(); });
  await again();
  expect(m.ws.saveProject).toHaveBeenCalledTimes(1);
  expect(made()).toEqual(["make clip:0"]);
});

it("opening another project from an unsaved one starts nothing", async () => {
  unsaved();
  const { again } = await open();
  m.ws = { ...m.ws, isProjectLoading: true };
  await again();
  firstSave();
  m.ws.isProjectLoading = false;
  await again();
  await tick(60_000);
  expect(background().toExport).toHaveLength(1);
  expect(made()).toEqual([]);
});

it("over the map a save after typing during the list's own save is not taken for that one", async () => {
  need("clip:0");
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws = { ...m.ws, savedAt: 1, isDirty: true };
  m.ws.saveProject.mockImplementation(async () => { m.ws = { ...m.ws, savedAt: 2, isDirty: true }; });
  const { again } = await open();
  await again();
  const listed = m.draft.mock.calls.length;
  m.ws = { ...m.ws, savedAt: 3, isDirty: false };
  await again();
  expect(m.draft).toHaveBeenCalledTimes(listed + 1);
});

it("over the map Try again and Resume do not wait", async () => {
  need("clip:0");
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws.savedAt = 1;
  const { again } = await open();
  act(() => background().pause());
  m.ws = { ...m.ws, savedAt: 2 };
  await again();
  act(() => background().resume());
  await tick();
  expect(made()).toEqual(["make clip:0"]);
  await done("clip:0", "No memory");
  m.ws = { ...m.ws, savedAt: 3 };
  await again();
  act(() => background().retry());
  await tick();
  expect(made()).toHaveLength(2);
});

it("does not start before Video was opened, but goes on over the map after that", async () => {
  need("clip:0", "clip:1");
  m.ui = { ...m.ui, editorMode: "map" };
  const { again } = await open();
  expect(made()).toEqual([]);
  expect(m.ws.mergeBackground).not.toHaveBeenCalled();
  m.ui = { ...m.ui, editorMode: "timeline" };
  await again();
  m.ui = { ...m.ui, editorMode: "map" };
  await again();
  await done("clip:0");
  expect(made()).toEqual(["make clip:0", "make clip:1"]);
});

it("Pause lets the current part finish, and is remembered", async () => {
  need("clip:0", "clip:1");
  const { unmount } = await open();
  act(() => background().pause());
  await done("clip:0");
  expect(made()).toEqual(["make clip:0"]);
  unmount();
  const dir = m.ws.metadata.directory_path;
  m.ws = { ...m.ws, metadata: { directory_path: "C:/other" } };
  need();
  (await open()).unmount();
  need("clip:1");
  m.ws = { ...m.ws, metadata: { directory_path: dir } };
  await open();
  expect(background().paused).toBe(true);
  expect(made()).toEqual(["make clip:0"]);
  act(() => background().resume());
  await tick();
  expect(made()).toEqual(["make clip:0", "make clip:1"]);
});

it("pausing between two voices stops the voice server", async () => {
  need("voice:leg:1", "voice:leg:2");
  await open();
  act(() => background().pause());
  await done("voice:leg:1");
  expect(made()).toEqual(["make voice:leg:1 --keep-server", "make idle"]);
});

it("an edit waits three seconds after the last key, then only that part is made again", async () => {
  need("clip:0", "voice:stop:0");
  world["clip:0"].state = world["voice:stop:0"].state = "ready";
  const { again } = await open();
  const type = async (text: string) => { m.ws = { ...m.ws, isDirty: true, waypoints: [{ attractionNarration: text }] }; await again(); };
  await type("a");
  await tick(2000);
  await type("ab");
  await tick(2000);
  expect(made()).toEqual([]);
  world["voice:stop:0"] = { state: "stale", key: "edited" };
  await tick(1100);
  expect(m.log).toEqual(["save", "make voice:stop:0"]);
});

it("a failed part is passed over until Try again", async () => {
  need("clip:0", "clip:1");
  await open();
  await done("clip:0", "No voice engine");
  await done("clip:1");
  expect(made()).toEqual(["make clip:0", "make clip:1"]);
  expect(Object.keys(background().failed)).toEqual(["clip:0"]);
  act(() => background().retry("clip:0"));
  await tick();
  expect(made()).toHaveLength(3);
});

it("a part that failed and was made after an edit is no longer a failed one", async () => {
  need("walk:1", "voice:leg:1");
  await open();
  await done("walk:1", "No map");
  world["walk:1"].key = "with its voice";
  await done("voice:leg:1");
  await done("walk:1");
  expect(background().failed).toEqual({});
  expect(background().errors).toEqual({});
});

it("a part that comes back unmade is a failed one, not an endless loop", async () => {
  need("clip:0");
  m.make.mockImplementation(async (payload: string) => { m.log.push(payload); return JSON.stringify(reply()); });
  await open();
  await tick(60000);
  expect(made()).toEqual(["make clip:0"]);
  expect(Object.keys(background().failed)).toEqual(["clip:0"]);
});

it("a script changed while its voice was made is voiced again", async () => {
  need("voice:stop:0");
  await open();
  const unmade = m.make.getMockImplementation()!;
  world["voice:stop:0"] = { state: "stale", key: "edited" };
  m.make.mockImplementation(unmade);
  const answer = finish["voice:stop:0"];
  finish["voice:stop:0"] = () => undefined;
  const old = world;
  world = { ...old }; // the reply is worked out from what is saved by then: still out of date
  Object.defineProperty(world["voice:stop:0"], "state", { get: () => "stale", set: () => undefined, enumerable: true, configurable: true });
  await act(async () => answer());
  await tick();
  expect(made()).toEqual(["make voice:stop:0", "make voice:stop:0"]);
  expect(background().failed).toEqual({});
});

it("a part of the project that was open before stays out of this one", async () => {
  need("clip:0");
  const { again } = await open();
  const merges = m.ws.mergeBackground.mock.calls.length;
  const late = finish["clip:0"];
  m.ws = { ...m.ws, metadata: { directory_path: "C:/next" } };
  m.draft.mockImplementation(async () => ({ success: true, parts: [], jobs: [] }));
  await again();
  expect(m.cancel).toHaveBeenCalled();
  await act(async () => late());
  await tick();
  expect(m.ws.mergeBackground.mock.calls.slice(merges).every(([dir]: string[]) => dir === "C:/next")).toBe(true);
  expect(background().jobs).toEqual([]);
});

it("an old project's out-of-date clips are left alone, also the next time", async () => {
  need("clip:0", "clip:1");
  world["clip:0"].state = "stale";
  m.ui = { ...m.ui, editorMode: "map" }; // looked at when the project opens, before anything is edited
  const { again } = await open();
  world["clip:1"].state = "stale";
  world["clip:1"].key = "edited";
  m.ui = { ...m.ui, editorMode: "timeline" };
  await again();
  expect(made()).toEqual(["make clip:1"]);
});

it("what the user asks for goes before the next part", async () => {
  need("clip:0", "clip:1");
  await open();
  act(() => void enqueue({ index: 3, kind: "photo", run: async () => void m.log.push("asked") }));
  await done("clip:0");
  await tick();
  expect(m.log.filter((l) => l !== "save")).toEqual(["make clip:0", "asked", "make clip:1"]);
});

it("the editor being locked for an export does not stop the parts that export waits for", async () => {
  need("clip:0");
  const { again } = await open();
  m.ui = { ...m.ui, isRendering: true };
  await again();
  expect(m.cancel).not.toHaveBeenCalled();
  await done("clip:0");
  need("clip:0", "clip:1");
  await tick();
  await act(async () => void refreshWork());
  await tick();
  expect(made()).toHaveLength(2);
});

it("an export finishes what is missing, also while paused, then holds the work", async () => {
  need("clip:0", "clip:1");
  await open();
  act(() => background().pause());
  await done("clip:0");
  let finished = false;
  void finishWork().then(() => (finished = true));
  await tick();
  expect(made()).toEqual(["make clip:0", "make clip:1"]);
  expect(finished).toBe(false);
  await done("clip:1");
  expect(finished).toBe(true);
  const release = holdWork();
  act(() => background().resume());
  need("clip:5");
  await act(async () => { await refreshWork(); });
  expect(made()).toHaveLength(2);
  release();
  await tick();
  expect(made()).toHaveLength(3);
});

it("an export makes an old project's out-of-date parts too; stopped, they wait again", async () => {
  need("clip:0", "clip:1");
  world["clip:0"].state = world["clip:1"].state = "stale";
  await open();
  expect(made()).toEqual([]);
  expect(background().toExport.map((j) => j.id)).toEqual(["clip:0", "clip:1"]); // the window's time counts them
  const stopped = expect(finishWork()).rejects.toThrow("Process was cancelled");
  await tick();
  expect(made()).toEqual(["make clip:0"]);
  act(() => stopWork());
  await stopped;
  await done("clip:0");
  expect(made()).toHaveLength(1);
  const finished = finishWork();
  await tick();
  await done("clip:1");
  await finished;
  expect(background().toExport).toEqual([]);
  need("clip:2");
  await act(async () => void refreshWork());
  await tick();
  await done("clip:2", "No internet connection");
  expect(background().left).toEqual([]);
  expect(background().toExport.map((j) => j.id)).toEqual(["clip:2"]); // the export tries it once more
});

it("an export does not take a list that could not be read for a finished one", async () => {
  need("clip:0");
  world["clip:0"].state = "ready";
  await open();
  m.draft.mockRejectedValue(new Error("Python is not found"));
  const failed = expect(finishWork()).rejects.toThrow("Python is not found");
  await tick();
  await failed;
  expect(background().unlisted).toBe("Python is not found");
  m.draft.mockImplementation(async () => reply());
  const finished = finishWork();
  await tick();
  await finished;
  expect(background().unlisted).toBe("");
});

it("gives the timeline as it is after a new list, or says why there is none", async () => {
  need("walk:1");
  world["walk:1"].state = "ready";
  await open();
  const recorded = { ...emptyTimeline(), overlays: [{ id: "box" }] };
  m.ws.mergeBackground.mockResolvedValue(recorded);
  let got: unknown;
  await act(async () => void (got = await relisted()));
  expect(got).toBe(recorded);
  m.draft.mockRejectedValue(new Error("Python is not found"));
  await act(async () => void (await expect(relisted()).rejects.toThrow("Python is not found")));
});

it("a stopped export stops waiting", async () => {
  need("clip:0");
  await open();
  const waiting = finishWork();
  const failed = expect(waiting).rejects.toThrow("Process was cancelled");
  await tick();
  act(() => stopWork());
  await failed;
  expect(m.cancel).not.toHaveBeenCalled(); // the part itself is still wanted
});

it("takes over the overview script that was written, before anything can save the old text over it", async () => {
  need("voice:script", "clip:0");
  await open();
  await done("voice:script");
  expect(m.ws.adoptRenderedOverview).toHaveBeenCalledWith(m.ws.metadata.directory_path);
  expect(m.ws.adoptRenderedOverview.mock.invocationCallOrder[0]).toBeLessThan(m.ws.mergeBackground.mock.invocationCallOrder[1]);
  await done("clip:0");
  expect(m.ws.adoptRenderedOverview).toHaveBeenCalledTimes(1);
});

it("exports without an overview script that could not be written", async () => {
  need("voice:script");
  await open();
  await done("voice:script", "Ollama is not running");
  const finished = finishWork();
  await tick();
  await done("voice:script", "Ollama is not running");
  await finished;
});

it("a page layout keeps today's Generate", async () => {
  m.draft.mockResolvedValue({ success: true, parts: [], jobs: [], page_layout: true });
  await open();
  expect(m.ws.mergeBackground).not.toHaveBeenCalled();
  expect(background().pageLayout).toBe(true);
});

it("goes on where it was after a generated picture was asked back, and leaves a replaced one alone", async () => {
  need("clip:1");
  const file = "assets/video/04_attraction_01_Falls.mp4";
  m.draft.mockImplementation(async () => ({ ...reply(), parts: [{ file_path: `C:/p/${file}`, jobs: ["clip:1"] }] }));
  m.ws.timeline = { ...emptyTimeline(), segments: [{ id: "a", video: "mine.mp4", replacedFrom: file }] };
  const { again } = await open();
  expect(made()).toEqual([]);
  m.ws = { ...m.ws, timeline: { ...emptyTimeline(), segments: [{ id: "a", video: file }] } };
  await again();
  expect(made()).toEqual(["make clip:1"]);
});

it("looks again after Regenerate: what depends on the new voice may be out of date", async () => {
  need("walk:1");
  world["walk:1"].state = "ready";
  await open();
  world["walk:1"] = { state: "stale", key: "longer" };
  await act(async () => void enqueue({ index: 1, kind: "voice", run: async () => undefined }));
  await tick();
  expect(made()).toEqual(["make walk:1"]);
});

it("a part shown as made does not hide a failed export", async () => {
  need("clip:0");
  await open();
  await done("clip:0", "No internet connection");
  const waiting = expect(finishWork()).rejects.toThrow("No internet connection");
  await tick();
  await done("clip:0", "No internet connection");
  await waiting;
});

it("shows how far the work is by its seconds, and does not go back when a voice brings a new walk", async () => {
  world = { "voice:leg:1": { state: "missing", key: "k", seconds: 20 }, "clip:0": { state: "missing", key: "k", seconds: 20 } };
  await open();
  await tick(10_000);
  expect(workProgress()).toEqual({ percent: 25, left: 30 });
  await tick(10_000);
  expect(workProgress()!.percent).toBe(47);
  world["walk:1"] = { state: "stale", key: "k2", seconds: 60 };
  await done("voice:leg:1");
  expect(workProgress()!.percent).toBe(47);
  expect(workProgress()!.left).toBe(80);
});

it("a new round of work starts at nothing", async () => {
  world = { "clip:0": { state: "missing", key: "k", seconds: 10 } };
  const { again } = await open();
  await tick(10_000);
  await done("clip:0");
  expect(workProgress()).toBeNull();
  world["clip:1"] = { state: "missing", key: "k", seconds: 10 };
  m.ws = { ...m.ws, waypoints: [{}] };
  await again();
  await tick(3100);
  expect(background().current).toEqual(["clip:1"]);
  expect(workProgress()!.percent).toBeLessThan(5);
});

const ready = (...ids: string[]) => { need(...ids); ids.forEach((id) => (world[id].state = "ready")); };

it("parts asked for again are made although they are ready, then leave the list", async () => {
  ready("voice:leg:1", "voice:leg:2", "clip:0", "clip:1");
  await open();
  expect(made()).toEqual([]);
  act(() => regenerateParts(["voice", "clip"]));
  await tick();
  expect(background().stage).toEqual({ kind: "voice", done: 0, total: 2 });
  await done("voice:leg:1");
  expect(background().stage).toEqual({ kind: "voice", done: 1, total: 2 });
  await done("voice:leg:2");
  await done("clip:0");
  await done("clip:1");
  expect(made()).toEqual(["make voice:leg:1 --force --keep-server", "make voice:leg:2 --force", "make clip:0 --force", "make clip:1 --force"]);
  expect(background().left).toEqual([]);
});

it("a part that can't be made again can be tried again, and does not stop an export", async () => {
  ready("clip:0");
  await open();
  act(() => regenerateParts(["clip"]));
  await tick();
  await done("clip:0", "No memory");
  expect(Object.keys(background().failed)).toEqual(["clip:0"]);
  act(() => background().retry("clip:0"));
  await tick();
  expect(made()).toEqual(["make clip:0 --force", "make clip:0 --force"]);
  const over = vi.fn();
  void finishWork().then(over);
  await done("clip:0", "No memory");
  await done("clip:0", "No memory");
  expect(over).toHaveBeenCalled(); // the clip it had is still there
});

it("goes on with what was asked for again after the project is opened again", async () => {
  ready("clip:0", "clip:1");
  const { unmount } = await open();
  act(() => regenerateParts(["clip"]));
  await tick();
  await done("clip:0");
  const mine = m.ws.metadata.directory_path;
  unmount();
  m.ws = { ...m.ws, metadata: { directory_path: "C:/other" } };
  ready();
  const other = await open();
  await done("clip:1", "Process was cancelled"); // as closing the project does
  other.unmount();
  m.log = [];
  ready("clip:0", "clip:1");
  m.ws = { ...m.ws, metadata: { directory_path: mine } };
  await open();
  expect(made()).toEqual(["make clip:1 --force"]);
});

it("Regenerate goes on although the work was paused, and leaves locked voices alone", async () => {
  ready("voice:stop:0", "voice:stop:1");
  m.ws.waypoints = [{ lockNarrationAudio: true }, {}];
  await open();
  act(() => background().pause());
  act(() => regenerateParts(["voice"]));
  await tick();
  expect(made()).toEqual(["make voice:stop:1 --force"]);
  expect(background().paused).toBe(false);
});

it("an export from the map lists and makes the parts although Video was never opened", async () => {
  need("clip:0");
  m.ui = { ...m.ui, editorMode: "map" };
  await open();
  expect(made()).toEqual([]);
  const over = vi.fn();
  void finishWork(newRun()).then(over);
  await tick();
  expect(made()).toEqual(["make clip:0"]);
  await done("clip:0");
  expect(over).toHaveBeenCalled();
});

it("an export's own round takes in the part that is being made when it starts", async () => {
  world = { "clip:0": { state: "missing", key: "k", seconds: 10 }, "clip:1": { state: "missing", key: "k", seconds: 10 } };
  await open();
  const round = newRun();
  void finishWork(round).catch(() => undefined);
  await tick(5000);
  expect(round.at([...background().left, { id: "export", seconds: 20 }]).percent).toBe(12);
  await done("clip:0");
  expect(round.at([...background().left, { id: "export", seconds: 20 }]).percent).toBeGreaterThanOrEqual(25);
});

it("hands on the times Python gave", async () => {
  need();
  m.draft.mockImplementation(async () => ({ ...reply(), record_seconds: { "1": 5 }, export_rates: { "1080p": 0.7 }, measured: true }));
  await open();
  expect(background()).toMatchObject({ recordSeconds: { "1": 5 }, exportRates: { "1080p": 0.7 }, measured: true });
});

it("over the map the parts are listed when the project opens and after each save, never by saving an edit itself", async () => {
  need("clip:0");
  localStorage.setItem(`navivi-background:${m.ws.metadata.directory_path}`, JSON.stringify({ old: {} }));
  m.ui = { ...m.ui, editorMode: "map" };
  m.ws.savedAt = 1;
  const { again } = await open();
  expect(m.draft).toHaveBeenCalledTimes(1);
  expect(background().toExport.map((j) => j.id)).toEqual(["clip:0"]);
  m.ws = { ...m.ws, waypoints: [{ id: "a" }], isDirty: true };
  await again();
  await tick(10_000);
  expect(m.log).toEqual([]); // auto-save may be ten minutes, or off
  expect(m.draft).toHaveBeenCalledTimes(1);
  m.ws = { ...m.ws, isDirty: false, savedAt: 2 };
  await again();
  expect(m.draft).toHaveBeenCalledTimes(2);
  m.ws = { ...m.ws, isDirty: true, savedAt: 3 }; // edited while it was being saved
  await again();
  expect(m.log).toEqual([]);
  expect(m.draft).toHaveBeenCalledTimes(2);
  expect(made()).toEqual([]);
});

it("says that it is listing the parts of a project it knows nothing of yet, once Video is open", async () => {
  need("clip:0");
  let answer!: () => void;
  m.draft.mockImplementationOnce(() => new Promise((r) => (answer = () => r(reply()))));
  m.ui = { ...m.ui, editorMode: "map" };
  const { again } = await open();
  expect(background().listing).toBe(false); // on the map nothing is made yet
  m.ui = { ...m.ui, editorMode: "timeline" };
  await again();
  expect(background().listing).toBe(true);
  answer();
  await tick();
  expect(background().listing).toBe(false);
  expect(background().stage).not.toBeNull();
});
