import { describe, expect, it } from "vitest";
import {
  duplicateSound, limitedStart, linkSound, moveSentence, moveSound, overlappingVoices, partsOf, patchSound, removeSentence, removeSound, resetSentence, sentenceShift, sentencesOn, setCuesLinked, splitSound, unlinkSound,
} from "../../../src/features/editor/audio";
import { emptyTimeline, layout, mergeDraft, mergeRender, placedCues, placedSounds, savedEditor, timelineFromPipeline, userEdit, type Sentence, type TimelineData } from "../../../src/features/editor/model";

// One voice of three sentences on the first walk, another voice on the second.
const said = (...lines: [string, number, number][]): Sentence[] => lines.map(([text, start, end]) => ({ text, start, end }));
const abc = said(["A.", 0, 2], ["B.", 2.5, 4.5], ["C.", 5, 7]);
const read = (sentences: Sentence[] | undefined, seconds = 7.2, offset = 0, video = 12) =>
  timelineFromPipeline({
    video_tracks: [
      { scene: "legs", clip_name: "02_waypoint_01_A", file_path: "1.mp4", audio_path: "one.wav", audio_offset: offset, ...(sentences ? { sentences } : {}), subtitles: (sentences ?? abc).map((s) => ({ start: s.start + offset, end: s.end + offset, text: s.text })) },
      { scene: "legs", clip_name: "02_waypoint_02_B", file_path: "2.mp4", audio_path: "two.wav", subtitles: [] },
    ],
  }, async (path) => ({ "one.wav": seconds, "two.wav": 4, "1.mp4": video, "2.mp4": 10 })[path]!);
const start = async (...args: Parameters<typeof read>) => mergeDraft(emptyTimeline(), await read(...args));
const one = (t: TimelineData) => t.sounds!.find((s) => s.path === "one.wav")!.id;
const at = (t: TimelineData, path = "one.wav") => placedSounds(t, layout(t).placed).filter((s) => s.path === path);
/** What is said when: each sentence a part says, with the second its words start and end. */
const heard = (t: TimelineData) =>
  at(t).flatMap((s) => sentencesOn(s).map((i) => {
    const x = s.sentences![i];
    return [x.text, +(s.globalStart + Math.max(x.start, s.trimIn) - s.trimIn).toFixed(3), +(s.globalStart + Math.min(x.end, s.trimIn + s.length) - s.trimIn).toFixed(3)];
  })).sort((a, b) => +a[1] - +b[1]);
const words = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.text, +c.globalStart.toFixed(3), +c.globalEnd.toFixed(3)]);
const natural = [["A.", 0, 2], ["B.", 2.5, 4.5], ["C.", 5, 7]];

describe("moving one sentence", () => {
  it("leaves the others at their second, and its subtitle goes with it", async () => {
    const t = await start(abc);
    expect(heard(t)).toEqual(natural);
    const moved = moveSentence(t, one(t), 1, 2.8);
    expect(heard(moved)).toEqual([["A.", 0, 2], ["B.", 2.8, 4.8], ["C.", 5, 7]]);
    expect(words(moved)).toEqual(heard(moved));
    expect(partsOf(moved, one(moved))).toHaveLength(3);
    expect([0, 1, 2].map((i) => sentenceShift(moved, one(moved), i))).toEqual([0, 0.3, 0]);
    expect(overlappingVoices(at(moved)).size).toBe(0); // only the pause of B is under C
  });

  it("does not take along a subtitle that is on the clip", async () => {
    const t = await start(abc);
    const free = setCuesLinked(t, [t.subtitles[1].id], false);
    expect(words(moveSentence(free, one(t), 1, 2.8))).toEqual(natural);
  });

  it("does not change the clip's length", async () => {
    const t = await start(abc, 7.2, 0, 5);
    const before = layout(t).placed.map((p) => p.length);
    expect(before[0]).toBeCloseTo(7.7);
    const moved = moveSentence(t, one(t), 1, 2.8);
    expect(layout(moved).placed.map((p) => p.length)).toEqual(before);
    expect(moved.segments[0].ownLength).toBe(true); // nor does the next recording
  });

  it("takes a time to 0.01 s, from any part of the voice", async () => {
    const t = await start(abc);
    const moved = moveSentence(t, one(t), 1, 2.8);
    const last = partsOf(moved, one(t))[2].id;
    expect(heard(moveSentence(moved, last, 1, 2.63))[1]).toEqual(["B.", 2.63, 4.63]);
  });

  it("stops at the sentences beside it, at 0:00, at the next voice and at the end of the video", async () => {
    const t = await start(abc);
    const id = one(t);
    expect(heard(moveSentence(t, id, 1, 9))[1]).toEqual(["B.", 3, 5]);
    expect(heard(moveSentence(t, id, 1, 0))[1]).toEqual(["B.", 2, 4]);
    expect(moveSentence(t, id, 0, -3)).toBe(t);
    expect(heard(moveSentence(t, id, 2, 30))[2]).toEqual(["C.", 10, 12]); // the voice of the second walk is at 12
    const alone = removeSound(t, t.sounds!.find((s) => s.path === "two.wav")!.id);
    expect(heard(moveSentence(alone, id, 2, 90))[2]).toEqual(["C.", 20, 22]);
  });

  it("stays when there is no room", async () => {
    const t = await start(said(["A.", 0, 2], ["B.", 2, 4.5], ["C.", 4.5, 7]));
    expect(moveSentence(t, one(t), 1, 3)).toBe(t);
    expect(moveSentence(t, one(t), 7, 3)).toBe(t);
  });

  it("goes back to its place, and the voice is one again", async () => {
    for (const video of [12, 5]) {
      const t = await start(abc, 7.2, 1, video);
      const id = one(t);
      for (const i of [0, 1, 2]) {
        const moved = moveSentence(t, id, i, heard(t)[i][1] as number + (i ? 0.3 : -0.4));
        expect(moved).not.toEqual(t);
        expect(resetSentence(moved, id, i)).toEqual(t);
      }
      const two = moveSentence(moveSentence(t, id, 2, 6.4), id, 1, 3.7);
      expect(resetSentence(resetSentence(two, id, 2), id, 1)).toEqual(t);
    }
  });

  it("shows no two subtitles at once where a pause is gone", async () => {
    const t = await start(abc);
    const long = { ...t, subtitles: t.subtitles.map((c) => (c.text === "B." ? { ...c, end: 5 } : c)) };
    expect(words(moveSentence(long, one(t), 1, 3)).slice(1)).toEqual([["B.", 3, 5], ["C.", 5, 7]]);
  });

  it("is kept in the file", async () => {
    const moved = moveSentence(await start(abc), one(await start(abc)), 1, 2.8);
    const t = userEdit(moved, moveSentence(await start(abc), "", 1, 2.8));
    expect(savedEditor({ editor: { version: 2, ...JSON.parse(JSON.stringify(t)) } })!.saved.sounds).toEqual(t.sounds);
  });
});

describe("the whole voice", () => {
  const moved = async () => {
    const t = await start(abc);
    return moveSentence(t, one(t), 1, 2.8);
  };

  it("moves, changes and goes as one", async () => {
    const t = await moved();
    for (const part of partsOf(t, one(t))) {
      expect(heard(moveSound(t, part.id, part.id === one(t) ? 1.5 : at(t).find((s) => s.id === part.id)!.globalStart + 1.5))).toEqual([["A.", 1.5, 3.5], ["B.", 4.3, 6.3], ["C.", 6.5, 8.5]]);
      expect(partsOf(patchSound(t, part.id, { volume: 0.4, muted: true }), part.id).map((s) => [s.volume, s.muted])).toEqual(Array(3).fill([0.4, true]));
      expect(at(removeSound(t, part.id))).toEqual([]);
      expect(words(removeSound(t, part.id))).toEqual(words(t));
    }
    expect(heard(moveSound(t, at(t)[2].id, 0))[0]).toEqual(["A.", 0, 2]); // not before the video
    expect(sentenceShift(moveSound(t, one(t), 1.5), one(t), 1)).toBe(0.3);
  });

  it("is unlinked and linked as one", async () => {
    const t = await moved();
    const free = unlinkSound(t, at(t)[1].id);
    expect(partsOf(free, one(t)).every((s) => !s.link)).toBe(true);
    expect(heard(free)).toEqual(heard(t));
    const late = moveSound(free, one(t), 10);
    const on = linkSound(late, at(late)[2].id);
    expect(partsOf(on, one(t)).map((s) => s.link!.clip)).toEqual(Array(3).fill(t.segments[0].id)); // under its start
    expect(heard(on)).toEqual(heard(late));
  });

  it("is copied as one, and the copy is another voice", async () => {
    const t = await moved();
    const made = duplicateSound(t, at(t)[1].id)!;
    expect(partsOf(made.timeline, made.sound.id)).toHaveLength(3);
    expect(partsOf(made.timeline, one(t))).toHaveLength(3);
    expect(heard(made.timeline).slice(3).map(([x]) => x)).toEqual(["A.", "B.", "C."]);
  });

  it("is two voices when it is cut, also inside a sentence", async () => {
    const t = await moved();
    const cut = splitSound(t, one(t), 3.8)!; // the middle of B
    const tail = at(cut).find((s) => s.globalStart === 3.8)!;
    expect(partsOf(cut, one(t)).flatMap(sentencesOn)).toEqual([0, 1]);
    expect(partsOf(cut, tail.id).flatMap(sentencesOn)).toEqual([1, 2]);
    expect(heard(moveSound(cut, tail.id, 4))).toEqual([["A.", 0, 2], ["B.", 2.8, 3.8], ["B.", 4, 5], ["C.", 5.2, 7.2]]);
    expect(heard(moveSentence(cut, tail.id, 1, 3.9))[2]).toEqual(["B.", 3.9, 4.9]);
  });

  it("loses one sentence", async () => {
    const t = await start(abc);
    const gone = removeSentence(t, one(t), 1);
    expect(heard(gone)).toEqual([natural[0], natural[2]]);
    expect(words(gone)).toEqual(natural); // its subtitle stays, as a deleted voice's does
    expect(at(removeSentence(removeSentence(gone, one(t), 0), at(gone)[1].id, 2))).toEqual([]);
  });

  it("never goes the other way than asked, where voices are over each other already", async () => {
    const t = await start(abc);
    const two = t.sounds!.find((s) => s.path === "two.wav")!.id;
    const over = moveSound({ ...t, sounds: t.sounds!.map((s) => (s.id === two ? { ...s, sentences: said(["D.", 0, 1], ["E.", 2, 3]) } : s)) }, two, 6);
    expect(limitedStart(over, two, 5.9)).toBe(6);
    expect(moveSentence(over, two, 0, 5.9)).toBe(over);
    expect(moveSentence(over, one(t), 2, 5.1)).toBe(over);
  });

  it("lets a sentence of another voice come no nearer than its words", async () => {
    const t = await start(abc);
    const two = t.sounds!.find((s) => s.path === "two.wav")!.id;
    expect(limitedStart(moveSentence(t, one(t), 2, 9), two, 3)).toBe(11);
  });
});

it("a voice on no clip stays in one piece when the clip under it gets another length", async () => {
  const all = await start(abc);
  const t = userEdit(all, removeSound(all, all.sounds!.find((s) => s.path === "two.wav")!.id));
  const mine = userEdit(t, moveSentence(moveSound(unlinkSound(t, one(t)), one(t), 9), one(t), 1, 11.8)); // the first clip ends at 12, under it
  const was = heard(mine);
  expect(was.map(([, a]) => a)).toEqual([9, 11.8, 14]);
  for (const video of [14, 8.5]) {
    const now = heard(mergeDraft(mine, await read(abc, 7.2, 0, video)));
    const by = +now[0][1] - +was[0][1];
    expect(now).toEqual(was.map(([x, a, b]) => [x, +(+a + by).toFixed(3), +(+b + by).toFixed(3)]));
  }
});

describe.each([["draft", mergeDraft], ["render", mergeRender]] as const)("a new recording in a %s", (_name, merge) => {
  const mine = async (index = 1, to = 2.8, from = abc) => {
    const t = await start(from);
    return userEdit(t, moveSentence(t, one(t), index, to));
  };
  const same = async (t: TimelineData, sentences: Sentence[], seconds: number) => {
    const next = merge(t, await read(sentences, seconds));
    expect(words(next).map(([x]) => x)).toEqual(heard(next).map(([x]) => x));
    expect(merge(next, await read(sentences, seconds)).sounds).toEqual(next.sounds); // read again: nothing moves
    return heard(next);
  };

  it("with the same times changes nothing", async () => {
    const t = await mine();
    expect(merge(t, await read(abc)).sounds).toEqual(t.sounds);
  });

  it("keeps a moved sentence where it was, the others follow the voice", async () => {
    expect(await same(await mine(), said(["A.", 0, 1.8], ["B.", 2.3, 4.3], ["C.", 5.5, 7.5]), 7.7)).toEqual([["A.", 0, 1.8], ["B.", 2.8, 4.8], ["C.", 5.5, 7.5]]);
  });

  it("never lets two sentences run into each other", async () => {
    // A is longer than where B was put; C comes with the pause it was recorded with.
    expect(await same(await mine(), said(["A.", 0, 4], ["B.", 4.5, 6.5], ["C.", 7, 9]), 9.2)).toEqual([["A.", 0, 4], ["B.", 4.5, 6.5], ["C.", 7, 9]]);
    expect(await same(await mine(1, 3), said(["A.", 0, 2], ["B.", 2.5, 5], ["C.", 5.2, 7]), 7.2)).toEqual([["A.", 0, 2], ["B.", 3, 5.5], ["C.", 5.7, 7.5]]);
  });

  it("puts a new sentence after the one before it", async () => {
    expect(await same(await mine(), said(["A.", 0, 2], ["B.", 2.5, 4.5], ["New.", 5, 6], ["C.", 6.5, 8.5]), 8.7)).toEqual([["A.", 0, 2], ["B.", 2.8, 4.8], ["New.", 5.3, 6.3], ["C.", 6.5, 8.5]]);
    expect((await same(await mine(), said(["New.", 0, 1], ["A.", 1.5, 3.5], ["B.", 4, 6], ["C.", 6.5, 8.5]), 8.7)).map(([x]) => x)).toEqual(["New.", "A.", "B.", "C."]);
  });

  it("takes out one that is gone", async () => {
    expect(await same(await mine(), said(["A.", 0, 2], ["C.", 2.5, 4.5]), 4.7)).toEqual([["A.", 0, 2], ["C.", 2.5, 4.5]]);
    expect(await same(await mine(), said(["B.", 0, 2], ["C.", 2.5, 4.5]), 4.7)).toEqual([["B.", 2.8, 4.8], ["C.", 5.3, 7.3]]);
  });

  it("keeps the place of one with other words", async () => {
    expect((await same(await mine(), said(["A.", 0, 2], ["Bee.", 2.5, 4.4], ["C.", 5, 7]), 7.2))[1]).toEqual(["Bee.", 2.8, 4.7]);
  });

  it("says each once in another order", async () => {
    const now = await same(await mine(), said(["B.", 0, 2], ["A.", 2.5, 4.5], ["C.", 5, 7]), 7.2);
    expect(now.map(([x]) => x)).toEqual(["B.", "A.", "C."]);
    expect(now[0]).toEqual(["B.", 0.3, 2.3]);
  });

  it("is one voice again when the whole script is new", async () => {
    const now = await same(await mine(), said(["X.", 0, 3], ["Y.", 3.5, 6]), 6.2);
    expect(now).toEqual([["X.", 0, 3], ["Y.", 3.5, 6]]);
  });

  it("does not bring back a deleted sentence", async () => {
    const t = await start(abc);
    const gone = userEdit(t, removeSentence(t, one(t), 1));
    const next = merge(gone, await read(said(["A.", 0, 2.2], ["B.", 2.7, 4.5], ["C.", 5, 7]), 7.2));
    expect(heard(next).map(([x]) => x)).toEqual(["A.", "C."]);
  });

  it("keeps a cut inside a sentence at its words", async () => {
    const t = await start(abc);
    const cut = splitSound(t, one(t), 3.5)!;
    const tail = at(cut)[1].id;
    const apart = userEdit(t, moveSound(cut, tail, 8));
    const next = merge(apart, await read(said(["A.", 0, 3], ["B.", 3.5, 5.5], ["C.", 6, 8]), 8.2));
    expect(heard(next)).toEqual([["A.", 0, 3], ["B.", 3.5, 4.5], ["B.", 8, 9], ["C.", 9.5, 11.5]]);
    const short = merge(apart, await read(said(["A.", 0, 3], ["B.", 3.5, 4.2], ["C.", 6, 8]), 8.2));
    expect(heard(short).map(([x]) => x)).toEqual(["A.", "B.", "C."]);
  });

  it("goes with the voice when that starts at another time", async () => {
    const next = merge(await mine(), await read(abc, 7.2, 1));
    expect(heard(next)).toEqual([["A.", 1, 3], ["B.", 3.8, 5.8], ["C.", 6, 8]]);
  });

  it("whose sentences are not known is one voice in its own place", async () => {
    for (const seconds of [4, 9]) {
      const next = merge(await mine(), await read(undefined, seconds));
      expect(at(next)).toMatchObject([{ globalStart: 0, trimIn: 0, length: seconds }]);
      expect(at(next)[0].shift).toBeUndefined();
      expect(at(next)[0].sentences).toBeUndefined();
      if (seconds > 7) expect(words(next)).toEqual(natural);
    }
  });

  it("without sentences is placed as before", async () => {
    const t = await start(undefined);
    const mine = userEdit(t, moveSound(t, one(t), 1));
    const next = merge(mine, await read(undefined, 9));
    expect(at(next)).toMatchObject([{ globalStart: 1, trimIn: 0, length: 9 }]);
    expect(at(next)[0].sentences).toBeUndefined();
    expect(at(merge(next, await read(abc, 9)))[0].sentences).toEqual(abc); // an older project learns them
  });
});
