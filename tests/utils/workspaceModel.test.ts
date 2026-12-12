import { describe, expect, it } from "vitest";
import {
  addRecent, historyKey, mergeRecents, mergeSavedAi, metadataFromProject, pickAiSettings, shouldAdoptOverview,
  waypointsFromProject, withSaved,
} from "../../src/utils/workspaceModel";

const recent = (path: string) => ({ name: path, path, lastOpened: 1 });

describe("workspace model", () => {
  it("loads stops with their defaults, sub course stops last", () => {
    const [main, sub] = waypointsFromProject({
      waypoints: [{ id: "a", lat: 1, lng: 2, label: "Temple", camera_pans: ["walkin"], image_display: "full", pauseAtWaypoint: false }],
      sub_course: { waypoints: [{ lat: 3, lng: 4, name: "Hut", branchOf: "a", customRoute: [[1, 2]], viaPoints: [] }] },
    });
    expect(main).toMatchObject({
      id: "a", name: "Temple", routeMode: "walking", imagePans: ["walkin"], imageDisplay: "full", pauseAtWaypoint: false,
      narration: "", videos: [], isStopBy: false, drawStyle: "linear",
    });
    expect(main.course).toBeUndefined();
    expect(sub).toMatchObject({ course: "sub", name: "Hut", branchOf: "a", customRoute: [[1, 2]], imageDisplay: "pip" });
    expect(sub.id).toBeTruthy();
    expect(sub.viaPoints).toBeUndefined();
  });

  it("keeps each photo's AI clip tick", () => {
    const [stop] = waypointsFromProject({ waypoints: [{ lat: 1, lng: 2, images: ["a.jpg", "b.jpg"], imageAi: [false, true] }] });
    expect(stop.imageAi).toEqual([false, true]);
  });

  it("reads a project's metadata, with the intro on unless it was turned off", () => {
    const data = { project_id: "p", user_id: "u", created_at: "c" };
    expect(metadataFromProject(data, "Untitled")).toMatchObject({
      project_id: "p", project_name: "Untitled", status: "saved", directory_path: "", enable_intro: true,
      overview_narration_is_auto: false,
    });
    expect(metadataFromProject({ ...data, project_name: "N", enable_intro: false }, "Untitled")).toMatchObject({ project_name: "N", enable_intro: false });
  });

  it("stamps a save's result on the metadata and keeps what was typed meanwhile", () => {
    const saved = withSaved({ video_title: "typed", thumbnail_path: "old" } as never, { projName: "N", projectDir: "D", projId: "I" });
    expect(saved).toEqual({ video_title: "typed", project_name: "N", status: "saved", directory_path: "D", project_id: "I", thumbnail_path: "" });
  });

  it("appends recents and disk finds after what is listed, without repeats, 50 at most", () => {
    const merged = mergeRecents([recent("a")], [recent("a"), recent("b")], [recent("b"), recent("a"), recent("c")]);
    expect(merged.map((r) => r.path)).toEqual(["a", "b", "c"]);
    expect(mergeRecents([], Array.from({ length: 60 }, (_, i) => recent(String(i))), undefined)).toHaveLength(50);
  });

  it("moves a reopened project to the front of the recents", () => {
    expect(addRecent([recent("a"), recent("b")], { ...recent("b"), name: "new" }).map((r) => r.name)).toEqual(["new", "a"]);
  });

  it("takes the saved AI choices over the defaults, and a change made before they loaded over both", () => {
    expect(pickAiSettings({ ai_model: "m", project_note: 1 } as never)).toEqual({ ai_model: "m" });
    expect(mergeSavedAi({ ai_features_enabled: true }, { ai_features_enabled: false, ai_model: "saved" }, { ai_model: "early" }))
      .toEqual({ ai_features_enabled: false, ai_model: "early" });
    expect(mergeSavedAi({ ai_features_enabled: true }, null, {})).toEqual({ ai_features_enabled: true });
  });

  it("adopts the rendered overview script only where the user wrote none", () => {
    const rendered = { overview_narration: "spoken" };
    const now = { directory_path: "D", overview_narration: "", overview_narration_is_auto: false };
    expect(shouldAdoptOverview(rendered, now as never, "D")).toBe(true);
    expect(shouldAdoptOverview(rendered, { ...now, overview_narration: "mine" } as never, "D")).toBe(false);
    expect(shouldAdoptOverview(rendered, { ...now, overview_narration: "auto", overview_narration_is_auto: true } as never, "D")).toBe(true);
    expect(shouldAdoptOverview(rendered, { ...now, overview_narration: "spoken", overview_narration_is_auto: true } as never, "D")).toBe(false);
    expect(shouldAdoptOverview(rendered, now as never, "other")).toBe(false);
    expect(shouldAdoptOverview(null, now as never, "D")).toBe(false);
  });

  it("reads the undo and redo shortcuts", () => {
    const key = (k: string, mods: object = {}) => historyKey({ key: k, ctrlKey: true, metaKey: false, shiftKey: false, ...mods });
    expect([key("z"), key("Z", { shiftKey: true }), key("y"), key("s"), key("z", { ctrlKey: false })]).toEqual(["undo", "redo", "redo", null, null]);
    expect(key("z", { ctrlKey: false, metaKey: true })).toBe("undo");
  });
});

describe("waypointsFromProject keeps fields it does not know", () => {
  it("puts them in `extra`, and leaves the known and derived ones out", () => {
    const [wp] = waypointsFromProject({ waypoints: [{ id: "a", lat: 1, lng: 2, label: "A", popup_image: [], legAscentM: 5, futureField: { x: 1 } }] });
    expect(wp.extra).toEqual({ futureField: { x: 1 } });
    const [plain] = waypointsFromProject({ waypoints: [{ id: "b", lat: 1, lng: 2, label: "B" }] });
    expect(plain.extra).toBeUndefined();
  });
});
