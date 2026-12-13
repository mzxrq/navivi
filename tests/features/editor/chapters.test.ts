import { describe, expect, it } from "vitest";
import { chapterList } from "../../../src/features/editor/chapters";
import { emptyTimeline, kindFromName, Segment, TimelineData } from "../../../src/features/editor/model";

const clip = (name: string, seconds: number, folder = "assets/video"): Segment => ({
  id: name + folder,
  label: name,
  kind: kindFromName(name),
  video: `${folder}/${name}.mp4`,
  videoDuration: seconds,
  trimIn: 0,
  trimOut: seconds,
  audioOffset: 0,
  volume: 1,
  muted: false,
  fadeIntoNext: 0,
});

const list = (segments: Segment[], stops: string[] = []) =>
  chapterList({ ...emptyTimeline(), segments } as TimelineData, stops, { intro: "Intro", overview: "Route overview" });

describe("chapterList", () => {
  it("starts each stop on arrival, or at the walk to it when it has no clip of its own", () => {
    const text = list(
      [
        clip("00_intro", 28),
        clip("01_overview", 16),
        clip("04_attraction_00_Bus_Stop", 12),
        clip("02_waypoint_01_St_Marys", 20),
        clip("02_waypoint_01_St_Marys_cont2", 5),
        clip("04_attraction_01_St_Marys", 15),
        clip("02_waypoint_02_Gose_Station", 17),
        clip("02_waypoint_03_Temple", 30),
        clip("98_finale", 12),
        clip("99_outro", 20),
      ],
      ["Bus Stop", "St. Mary's"],
    );
    expect(text).toBe(["0:00 Intro", "0:28 Route overview", "0:44 Bus Stop", "1:21 St. Mary's", "1:36 Gose Station", "1:53 Temple"].join("\n"));
  });

  // A leg with stop-bys on it is numbered by where it leaves from, so its number is not its destination's.
  it("lists a stop once when its walk and its clip have different numbers, and again when the trip returns to it", () => {
    const text = list([
      clip("00_intro", 20),
      clip("02_waypoint_01_Shrine", 15),
      clip("04_attraction_01_Stone", 12),
      clip("02_waypoint_01_Shrine_cont2", 15),
      clip("04_attraction_05_Shrine", 20),
      clip("02_waypoint_06_Battery", 30),
      clip("04_attraction_07_Battery", 20),
      clip("02_waypoint_08_Shrine", 30),
    ]);
    expect(text).toBe("0:00 Intro\n0:35 Stone\n1:02 Shrine\n1:52 Battery\n2:12 Shrine");
  });

  it("merges a chapter under 10 seconds into the one before, the last one too", () => {
    const text = list([
      clip("00_intro", 12),
      clip("04_attraction_01_Near", 4),
      clip("02_waypoint_02_Close", 3),
      clip("04_attraction_02_Close", 30),
      clip("04_attraction_03_Far", 20),
      clip("04_attraction_04_Too_Late", 6),
    ]);
    // "Near" would last 7 s and "Too Late" 6 s.
    expect(text).toBe("0:00 Intro\n0:19 Close\n0:49 Far");
  });

  it("starts at 0:00 and does not pair a sub course clip with a main course walk", () => {
    const text = list([
      clip("02_waypoint_01_Gate", 20),
      clip("04_attraction_02_Hall", 20),
      clip("04_attraction_01_Gate", 20, ".navivi/sub_course/video"),
    ]);
    expect(text).toBe("0:00 Gate\n0:20 Hall\n0:40 Gate");
  });

  it("gives nothing when YouTube would ignore the list (fewer than three chapters)", () => {
    expect(list([clip("00_intro", 20), clip("04_attraction_01_Only", 20)])).toBe("");
  });
});
