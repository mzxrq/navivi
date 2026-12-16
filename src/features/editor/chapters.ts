// A "0:00 Name" list of the video's stops, to paste into a YouTube description.
import { layout, sourceOf, TimelineData } from "./model";
import { formatTime } from "./player";

// YouTube ignores the whole list with fewer chapters than this, or with a shorter one.
const MIN_CHAPTERS = 3;
const MIN_CHAPTER = 10;

// Same as Python's safe_label (videopipeline/helpers.py), which names the clip files.
const safeLabel = (label: string) => label.replace(/[^\p{L}\p{N} _-]/gu, "").trim().replace(/ /g, "_");

export function chapterList(timeline: TimelineData, stopNames: string[], words: { intro: string; overview: string }): string {
  const { placed, total } = layout(timeline);
  const chapters: { start: number; title: string }[] = [];
  // Stops walked to whose own clip is still to come. Paired by name: with stop-bys on a leg, its number is not its destination's.
  const walking = new Map<string, { start: number; title: string }>();
  for (const { seg, start } of placed) {
    const file = sourceOf(seg).split(/[\\/]/).pop()!.replace(/\.[^.]+$/, "");
    const stop = /(02_waypoint|04_attraction)_\d+_(.+?)(?:_cont\d+|_padded|_burned|_subtitled)*$/.exec(file);
    if (!stop) {
      if (seg.kind === "intro" || seg.kind === "overview") chapters.push({ start: Math.floor(start), title: words[seg.kind] });
      continue;
    }
    const [, type, name] = stop;
    const key = `${/[\\/]sub_course[\\/]/.test(sourceOf(seg)) ? "sub" : "main"} ${name}`;
    const chapter = { start: Math.floor(start), title: stopNames.find((n) => safeLabel(n) === name) ?? name.replace(/_/g, " ") };
    const walk = walking.get(key);
    // A stop's chapter starts on arrival: its own clip replaces the walk that leads to it.
    if (type === "04_attraction") {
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
