import { describe, expect, it } from "vitest";
import { linkSound, moveSound, removeSound, unlinkSound } from "../../../src/features/editor/audio";
import { emptyTimeline, insertFootage, layout, mergeDraft, mergeRender, placedCues, placedSounds, timelineFromPipeline, userEdit, type TimelineData } from "../../../src/features/editor/model";

// A voice belongs to the clip the render made it for, whatever its file is called and wherever the user put it.
type Part = Record<string, unknown>;
const files: Record<string, number> = { "02_waypoint_01_Shop.wav": 4, "02_waypoint_02_Falls.wav": 6, "02_waypoint_03_Shop.wav": 9, "00_overview_narration.wav": 15 };
const leg = (n: number, to: string, audio?: string, over: Part = {}): Part => {
  const words = [{ start: 0, end: 3, text: `leg ${n}` }];
  return { scene: "legs", clip_name: `02_waypoint_0${n}_${to}`, file_path: `02_waypoint_0${n}_${to}.mp4`, subtitles: words, ...(audio ? { audio_path: audio } : { voice: "estimated" }), ...over };
};
const read = (parts: Part[]) => timelineFromPipeline({ video_tracks: parts }, async (path) => files[path] ?? 10);
const one = "02_waypoint_01_Shop.wav", two = "02_waypoint_02_Falls.wav", three = "02_waypoint_03_Shop.wav";
const legs = (a?: string, b?: string, c?: string, over: Part = {}) => read([leg(1, "Falls", a, over), leg(2, "Shop", b), leg(3, "Home", c)]);
const merges = [["draft", mergeDraft], ["render", mergeRender]] as const;
const heard = (t: TimelineData) => placedSounds(t, layout(t).placed).map((s) => [s.path, s.globalStart]);
const words = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.text, c.globalStart]).sort((a, b) => +a[1] - +b[1]);
const idOf = (t: TimelineData, path: string) => t.sounds!.find((s) => s.path === path)!.id;

describe.each(merges)("a %s with one voice missing", (_name, merge) => {
  it("does not give it the voice of another stop with the same name", async () => {
    const t = mergeDraft(emptyTimeline(), await legs(one, two, three));
    const waiting = merge(userEdit(t, t), await legs(undefined, two, three));
    expect(heard(waiting)).toEqual(heard(t));
    expect(words(waiting)).toEqual(words(t));
    expect(heard(merge(waiting, await legs(one, two, three)))).toEqual(heard(t));
    expect(heard(merge(userEdit(t, t), await legs(undefined, two, three, { voice: undefined })))).toEqual([[two, 10], [three, 20]]); // its script is empty now
  });

  it("does not bring back a deleted one", async () => {
    const t = mergeDraft(emptyTimeline(), await legs(one, two, three));
    const mine = userEdit(t, removeSound(t, idOf(t, one)));
    expect(heard(merge(mine, await legs(one, two, undefined))).map(([p]) => p)).toEqual([two, three]);
  });

  it("keeps the place the user gave it, on another clip or on their own", async () => {
    const t = mergeDraft(emptyTimeline(), await legs(one, two, three));
    const onNext = linkSound(moveSound(unlinkSound(t, idOf(t, one)), idOf(t, one), 16), idOf(t, one));
    const added = insertFootage(t, 3, { rel: "mine.mp4", duration: 10, name: "mine" });
    const onMine = linkSound(moveSound(unlinkSound(added, idOf(added, one)), idOf(added, one), 32), idOf(added, one));
    for (const mine of [onNext, onMine].map((x) => userEdit(t, x))) {
      const waiting = merge(mine, await legs(undefined, two, three));
      expect(heard(waiting)).toEqual(heard(mine));
      const back = merge(waiting, await legs(one, two, three));
      expect(heard(back)).toEqual(heard(mine));
      expect(words(back)).toEqual(words(mine));
    }
  });

  it("keeps the overview's, which starts on the intro", async () => {
    const parts = (over: Part) => read([
      { scene: "intro", clip_name: "00_intro", file_path: "00_intro.mp4" },
      { scene: "overview", clip_name: "01_overview", file_path: "01_overview.mp4", subtitles: [{ start: 0, end: 5, text: "the way" }], ...over },
    ]);
    const there = await parts({ audio_path: "00_overview_narration.wav", audio_start: 2, audio_offset: -8 });
    const t = mergeDraft(emptyTimeline(), there);
    const quiet = { ...t, sounds: t.sounds!.map((s) => ({ ...s, volume: 0.5 })) };
    for (const mine of [quiet, userEdit(t, quiet)]) {
      const waiting = merge(mine, await parts({ voice: "estimated" }));
      expect(words(waiting)).toEqual(words(t));
      const back = merge(waiting, there);
      expect(back.sounds).toMatchObject([{ path: "00_overview_narration.wav", volume: 0.5, start: 2 }]);
      expect(words(back)).toEqual(words(t));
    }
  });
});
