import { describe, expect, it } from "vitest";
import { reviewClips } from "../../src/utils/reviewClips";

const stops = ["寺田橋バス停", "葛木水分神社", "中村家住宅"].map((name, i) => ({ id: `w${i}`, name, lat: 0, lng: 0 })) as any[];
const track = (video: string, audio?: string) => ({ file_path: `C:/p/assets/video/route/${video}.mp4`, audio_path: audio ? `C:/p/assets/audio/${audio}.wav` : null });

describe("reviewClips", () => {
  it("gives a walk the voice the pipeline gave it, which belongs to the stop it walks to", () => {
    const [first, second] = reviewClips([track("02_waypoint_01_葛木水分神社", "02_waypoint_02_葛木水分神社"), track("02_waypoint_02_中村家住宅", "02_waypoint_03_中村家住宅")], stops);
    expect(first).toMatchObject({ kind: "leg", legNumber: 1, from: stops[0], to: stops[1], narration: "arrival", voiceStop: stops[1], voiceFile: "C:/p/assets/audio/02_waypoint_02_葛木水分神社.wav" });
    // the redo of the video still goes by the clip's own number
    expect(first.wp).toBe(stops[0]);
    expect(second.voiceStop).toBe(stops[2]);
  });

  it("gives each piece of a split walk its own row and only its own voice", () => {
    const rows = reviewClips([track("02_waypoint_01_中村家住宅", "02_waypoint_02_葛木水分神社"), track("02_waypoint_01_中村家住宅_cont2")], stops);
    expect(rows[0].id).not.toBe(rows[1].id);
    expect(rows.map((r) => [r.part, r.to?.name, r.voiceStop?.name])).toEqual([[1, "中村家住宅", "葛木水分神社"], [2, "中村家住宅", undefined]]);
  });

  it("offers nothing to edit on a sub course clip", () => {
    const [row] = reviewClips([{ file_path: "C:/p/.navivi/sub_course/assets/video/04_attraction_01_x.mp4", audio_path: "C:/p/.navivi/sub_course/assets/audio/04_attraction_01_x.wav" }], stops);
    expect(row).toMatchObject({ kind: "other", id: "sub-04_attraction_01_x.mp4" });
    expect(row.voiceStop).toBeUndefined();
    expect(row.voiceFile).toBeUndefined();
  });

  it("does not name a voice whose file number points at another stop", () => {
    const [row] = reviewClips([track("02_waypoint_01_中村家住宅", "02_waypoint_03_古い名前")], stops);
    expect(row.voiceStop).toBeUndefined();
  });
});
