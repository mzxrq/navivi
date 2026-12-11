// Mirrors CUE_RE in services/localization/cues.py (tests/fixtures/cue_tags.json checks both).
export const CUE_SOURCE = String.raw`\{(start|arrive|end|distance|route|extras|closed|permit|scene|next|/slow|/fast|/stop|slow|fast|stop|at \d+(?:\.\d+)?%|at \d+|walk on \d+(?:\.\d+)?|/view|view wait slow:[^{}]+|view wait slow|view wait:[^{}]+|view:[^{}]+|view wait|view|/turn|turn wait|turn|open|close|photo:[^{}]+|goPre\d+|go|\d+)\}`;
export const cueRegex = () => new RegExp(CUE_SOURCE, "g");
const isCue = (tag: string) => new RegExp(`^${CUE_SOURCE}$`).test(`{${tag}}`);

export type PairKind = "slow" | "fast" | "stop" | "view" | "turn";
export interface CueToken { tag: string; from: number; to: number }

export const findCues = (text: string): CueToken[] =>
  [...text.matchAll(cueRegex())].map((m) => ({ tag: m[1], from: m.index, to: m.index + m[0].length }));

export function cueKind(tag: string): PairKind | null {
  const m = tag.match(/^\/?(slow|fast|stop)$|^\/?(turn)$|^(turn) wait$|^\/(view)$|^(view)(?: wait(?: slow)?)?(?::.*)?$/);
  return m ? ((m[1] ?? m[2] ?? m[3] ?? m[4] ?? m[5]) as PairKind) : null;
}

// As _CueScan: a closer belongs to the latest opener of its kind, and only while that one is still open.
export function partnerOf(cues: CueToken[], index: number): number {
  const latest: Partial<Record<PairKind, number>> = {};
  const partner = new Map<number, number>();
  cues.forEach((cue, i) => {
    const kind = cueKind(cue.tag);
    if (!kind) return;
    if (!cue.tag.startsWith("/")) {
      latest[kind] = i;
      return;
    }
    const open = latest[kind];
    if (open !== undefined && !partner.has(open)) partner.set(open, i).set(i, open);
  });
  return partner.get(index) ?? -1;
}

export function moveCue(text: string, index: number, to: number): string {
  const cues = findCues(text);
  const cue = cues[index];
  if (!cue) return text;
  const at = snapCaret(text, Math.max(0, Math.min(to, text.length)));
  const kind = cueKind(cue.tag);
  if (kind) {
    const sameKind = (c: CueToken) => cueKind(c.tag) === kind;
    const prev = cues.slice(0, index).filter(sameKind).pop();
    const next = cues.slice(index + 1).find(sameKind);
    if ((prev && at < prev.to) || (next && at > next.from)) return text;
  }
  if (at >= cue.from && at <= cue.to) return text;
  const marker = text.slice(cue.from, cue.to);
  const rest = text.slice(0, cue.from) + text.slice(cue.to);
  const into = at > cue.from ? at - marker.length : at;
  return rest.slice(0, into) + marker + rest.slice(into);
}

// The pieces that go when `index` is deleted: a pace pair goes whole; a view or turn closer goes alone.
function doomed(cues: CueToken[], index: number): CueToken[] {
  const { tag } = cues[index];
  const kind = cueKind(tag);
  const partner = partnerOf(cues, index);
  const both = partner >= 0 && (kind === "slow" || kind === "fast" || kind === "stop" || !tag.startsWith("/"));
  return (both ? [index, partner] : [index]).map((i) => cues[i]);
}

const without = (text: string, gone: CueToken[]) =>
  [...gone].sort((a, b) => b.from - a.from).reduce((s, c) => s.slice(0, c.from) + s.slice(c.to), text);

export function deleteCue(text: string, index: number): string {
  const cues = findCues(text);
  return cues[index] ? without(text, doomed(cues, index)) : text;
}

export function retagCue(text: string, index: number, tag: string): string {
  const cue = findCues(text)[index];
  return cue && isCue(tag) ? `${text.slice(0, cue.from)}{${tag}}${text.slice(cue.to)}` : text;
}

const PAIRED = new Set(["slow", "fast", "stop"]); // inserted as {tag}…{/tag} around the selection

/** The text with {tag} put at the caret (or over the selection), plus where the caret goes afterwards. */
export function insertCue(text: string, tag: string, from: number, to: number): { text: string; caret: number } {
  const start = Math.max(0, Math.min(from, text.length));
  const end = Math.max(start, Math.min(to, text.length));
  const marker = `{${tag}}`;
  if (PAIRED.has(tag)) {
    const inside = text.slice(start, end);
    return { text: text.slice(0, start) + marker + inside + `{/${tag}}` + text.slice(end), caret: start + marker.length + inside.length };
  }
  return { text: text.slice(0, start) + marker + text.slice(end), caret: start + marker.length };
}

/** `pos` moved out of any piece: onward in the direction of travel from `prev`, else to the nearer edge. */
export function snapCaret(text: string, pos: number, prev?: number): number {
  const cue = findCues(text).find((c) => pos > c.from && pos < c.to);
  if (!cue) return pos;
  const forward = prev === undefined ? pos - cue.from >= cue.to - pos : pos > prev;
  return forward ? cue.to : cue.from;
}

export function deleteAt(text: string, caret: number, dir: "back" | "forward"): { text: string; caret: number } | null {
  const cues = findCues(text);
  const index = cues.findIndex((c) => (dir === "back" ? c.to === caret : c.from === caret));
  if (index < 0) return null;
  const gone = doomed(cues, index);
  const { from } = cues[index];
  const before = gone.filter((c) => c.from < from).reduce((n, c) => n + c.to - c.from, 0);
  return { text: without(text, gone), caret: from - before };
}

export type CueValue = { field: "stop" | "at" | "seconds" | "view" | "photo"; value: string; photo: string };

export function cueValue(tag: string): CueValue | null {
  const of = (field: CueValue["field"], value: string, photo = ""): CueValue => ({ field, value, photo });
  if (/^\d+$/.test(tag)) return of("stop", tag);
  if (tag.startsWith("at ")) return of("at", tag.slice(3));
  if (tag.startsWith("walk on ")) return of("seconds", tag.slice(8));
  const view = tag.match(/^view(?: wait(?: slow)?)?(?::(.*))?$/);
  if (view) return of("view", view[1] ?? "");
  const photo = tag.match(/^photo:(.*?)(?:#(\d+))?$/);
  return photo ? of("photo", photo[1], photo[2] ?? "") : null;
}

/** The tag with its value replaced, or null when the result would not be a cue (the voice would read it). */
export function setCueValue(tag: string, value: string, photo = ""): string | null {
  const current = cueValue(tag);
  if (!current || !/^\d*$/.test(photo)) return null;
  const next = {
    stop: value,
    at: `at ${value}`,
    seconds: `walk on ${value}`,
    view: tag.split(":")[0] + (value ? `:${value}` : ""),
    photo: value ? `photo:${value}${photo ? `#${photo}` : ""}` : "",
  }[current.field];
  return isCue(next) && cueValue(next)?.field === current.field ? next : null;
}
