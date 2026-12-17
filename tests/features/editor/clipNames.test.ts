import { describe, expect, it } from "vitest";
import { clipStop, clipTitle, ClipWords } from "../../../src/features/editor/clipNames";
import { kindFromName, Segment } from "../../../src/features/editor/model";

const clip = (name: string, folder = "assets/video", label = name): Segment => ({
  id: name,
  label,
  kind: kindFromName(name),
  video: `${folder}/${name}.mp4`,
  videoDuration: 5,
  trimIn: 0,
  trimOut: 5,
  audioOffset: 0,
  volume: 1,
  muted: false,
  fadeIntoNext: 0,
});

const words: ClipWords = { walkTo: (n) => `Walk to ${n}`, overview: "Course overview", intro: "Intro", outro: "Ending", finale: "Finale" };
const title = (seg: Segment, stops: string[] = []) => clipTitle(seg, stops, words);

describe("clipTitle", () => {
  it("names walks, stops and the fixed parts", () => {
    expect(title(clip("02_waypoint_01_三段壁"))).toBe("Walk to 三段壁");
    expect(title(clip("04_attraction_01_三段壁"))).toBe("三段壁");
    expect(title(clip("02_waypoint_01_三段壁_cont2"))).toBe("Walk to 三段壁");
    expect(title(clip("01_overview"))).toBe("Course overview");
    expect(title(clip("00_intro"))).toBe("Intro");
    expect(title(clip("99_outro"))).toBe("Ending");
    expect(title(clip("98_finale"))).toBe("Finale");
  });

  it("maps a stripped file name back to the stop's real name", () => {
    expect(title(clip("02_waypoint_05_とれとれ市場_南紀白浜__Toretore"), ["とれとれ市場 南紀白浜 — Toretore"])).toBe(
      "Walk to とれとれ市場 南紀白浜 — Toretore",
    );
    expect(title(clip("04_attraction_02_St_Marys"), ["St. Mary's"])).toBe("St. Mary's");
  });

  it("keeps a name the user typed", () => {
    expect(title(clip("02_waypoint_01_三段壁", "assets/video", "Cliff walk"))).toBe("Cliff walk");
    expect(title(clip("my_drone_shot"))).toBe("my_drone_shot");
  });
});

describe("clipStop", () => {
  it("marks clips of a sub-course", () => {
    expect(clipStop(clip("02_waypoint_01_A", "assets/video/sub_course/x"))).toEqual({ type: "walk", name: "A", sub: true });
    expect(clipStop(clip("04_attraction_01_A"))).toEqual({ type: "stop", name: "A", sub: false });
    expect(clipStop(clip("01_overview"))).toBeNull();
  });
});
