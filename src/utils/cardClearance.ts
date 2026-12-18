export type CardBox = [number, number, number, number]; // x, y, width, height in px of a 1920x1080 frame

const FRAME_H = 1080;
const GAP = 16;
const BAND = [320, 1600] as const;

/** Twin of Python's `clear_margin`: the subtitle's distance from its edge once it clears the cards it would cover. */
export function clearMargin(position: "top" | "middle" | "bottom", marginV: number, blockH: number, cards: CardBox[]): number {
  if (position === "middle") return marginV;
  let m = marginV;
  for (let i = 0; i <= cards.length; i++) {
    const top = position === "bottom" ? FRAME_H - m - blockH : m;
    const hit = cards.filter((c) => c[0] < BAND[1] && c[0] + c[2] > BAND[0] && c[1] < top + blockH && c[1] + c[3] > top);
    if (!hit.length) return m;
    m = position === "bottom" ? Math.max(...hit.map((c) => FRAME_H - c[1] + GAP)) : Math.max(...hit.map((c) => c[1] + c[3] + GAP));
    if (m < 0 || m + blockH > FRAME_H) return marginV;
  }
  return marginV;
}
