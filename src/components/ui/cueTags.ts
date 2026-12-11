import { t } from "@lingui/core/macro";

export type CueTag = "start" | "arrive" | "end" | "n" | "go" | "next" | "view" | "view wait" | "view wait slow" | "/view" | "turn" | "turn wait" | "/turn" | "slow" | "fast" | "stop" | "walk on 6" | "at 1" | "at 50%" | "distance" | "closed" | "extras" | "scene" | "open" | "close" | "photo";

export const getCueHints = (): Record<CueTag, string> => ({
  start: t`Insert a cue: the walk starts moving at this point`,
  arrive: t`Insert a cue: the walk is nearly at the stop at this point`,
  end: t`Insert a cue: the stop is reached at this point`,
  n: t`Insert a cue: the overview stops at the next numbered stop here, while the voice describes it`,
  go: t`Insert a cue: the description of that stop ends here and the overview moves on`,
  next: t`Insert a cue: the next photo comes in here`,
  view: t`Insert a cue: the next street view photo pops up here`,
  "view wait": t`Insert a cue: the walker stops at the next street view and its photo pops up here, until {/view}`,
  "view wait slow": t`Insert a cue: like '{view wait}', but the walker slows down as it comes to the street view`,
  "/view": t`Insert a cue: the street view photo goes away here (without it: at the end of the sentence)`,
  turn: t`Insert a cue: the next automatic turn photo pops up here`,
  "turn wait": t`Insert a cue: the walker stops at the next turn photo and it pops up here, until {/turn}`,
  "/turn": t`Insert a cue: the turn photo goes away here (without it: at the end of the sentence)`,
  slow: t`Walk slower while the voice says the selected words (the rest of the walk makes up the time)`,
  fast: t`Walk faster while the voice says the selected words (the rest of the walk makes up the time)`,
  stop: t`Stand still while the voice says the selected words, then walk on`,
  "walk on 6": t`Insert a cue: the walker keeps walking 6 s after the voice ends and arrives then (change the number; replaces {end})`,
  "at 1": t`Insert a cue: the walker must be at the leg's 1st turn here, rushing if it must (change the number)`,
  "at 50%": t`Insert a cue: the walker must be 50% of the way to this stop here (change the number)`,
  distance: t`Insert a cue: the sentence about the total distance ends here`,
  closed: t`Insert a cue: the places that can't be visited appear here`,
  extras: t`Insert a cue: the stop-bys appear on the map here`,
  scene: t`Insert a cue: the intro cuts to its next scene here`,
  open: t`Insert a cue: the intro heading appears here`,
  close: t`Insert a cue: the intro heading fades out here`,
  photo: t`Insert a cue: that stop's photo shows in the intro from here`,
});

/** The cue buttons of a walking leg's script. */
export function legCues(streetViews: boolean, turnPhotos: boolean): CueTag[] {
  return [
    "start", "arrive", "end", "slow", "fast", "stop", "walk on 6", "at 1", "at 50%",
    ...(streetViews ? (["view", "view wait", "view wait slow", "/view"] as CueTag[]) : []),
    ...(turnPhotos ? (["turn", "turn wait", "/turn"] as CueTag[]) : []),
  ];
}

/** The hint for a tag as written in a script, which may carry a number or a name. */
export function cueHint(tag: string): string | undefined {
  const key = /^\d+$/.test(tag) ? "n" : tag.startsWith("at ") ? (tag.endsWith("%") ? "at 50%" : "at 1") : tag.startsWith("walk on ") ? "walk on 6" : tag.split(":")[0];
  return getCueHints()[key as CueTag];
}

// What a cue is for: its color, and its group in the tray (listed in this order).
export const CUE_GROUPS = ["walk", "stops", "pace", "timing", "photos", "map", "intro"] as const;
export type CueGroup = (typeof CUE_GROUPS)[number];

export function cueGroup(tag: string): CueGroup {
  if (/^(start|arrive|end)$/.test(tag)) return "walk";
  if (/^(\d+|n|go|goPre\d+)$/.test(tag)) return "stops";
  if (/^\/?(slow|fast|stop)$/.test(tag)) return "pace";
  if (/^(at |walk on )/.test(tag)) return "timing";
  if (/^(next|photo|\/?view|\/?turn)/.test(tag)) return "photos";
  return /^(open|close|scene)$/.test(tag) ? "intro" : "map";
}

export const getCueGroupLabels = (): Record<CueGroup, string> => ({
  walk: t`Walk`,
  stops: t`Stops`,
  pace: t`Pace`,
  timing: t`Timing`,
  photos: t`Photos`,
  map: t`Map`,
  intro: t`Intro`,
});
