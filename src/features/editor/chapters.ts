// A "0:00 Name" list of the video's stops, to paste into a YouTube description.
import { clipStop, stopNameOf } from "./clipNames";
import { layout, TimelineData } from "./model";
import { formatTime } from "./player";

// YouTube ignores the whole list with fewer chapters than this, or with a shorter one.
const MIN_CHAPTERS = 3;
const MIN_CHAPTER = 10;

export function chapterList(timeline: TimelineData, stopNames: string[], words: { intro: string; overview: string }): string {
  const { placed, total } = layout(timeline);
  const chapters: { start: number; title: string }[] = [];
  // Stops walked to whose own clip is still to come. Paired by name: with stop-bys on a leg, its number is not its destination's.
  const walking = new Map<string, { start: number; title: string }>();
  for (const { seg, start } of placed) {
    const stop = clipStop(seg);
    if (!stop) {
      if (seg.kind === "intro" || seg.kind === "overview") chapters.push({ start: Math.floor(start), title: words[seg.kind] });
      continue;
    }
    const key = `${stop.sub ? "sub" : "main"} ${stop.name}`;
    const chapter = { start: Math.floor(start), title: stopNameOf(stop.name, stopNames) };
    const walk = walking.get(key);
    // A stop's chapter starts on arrival: its own clip replaces the walk that leads to it.
    if (stop.type === "stop") {
      if (walk) walk.start = chapter.start;
      else chapters.push(chapter);
      walking.delete(key);
    } else if (!walk) {
      walking.set(key, chapter);
      chapters.push(chapter);
    }
  }

  chapters.sort((a, b) => a.start - b.start);
  const list = chapters.filter((c, i) => c.title !== chapters[i - 1]?.title);
  if (list.length) list[0].start = 0;
  let end = Math.floor(total);
  for (let i = list.length - 1; i > 0; i--) {
    if (end - list[i].start >= MIN_CHAPTER) end = list[i].start;
    else list.splice(i, 1);
  }
  while (list.length > 1 && list[1].start < MIN_CHAPTER) list.splice(1, 1);
  return list.length < MIN_CHAPTERS ? "" : list.map((c) => `${formatTime(c.start, false)} ${c.title}`).join("\n");
}
