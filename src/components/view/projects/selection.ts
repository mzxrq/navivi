/** Where the arrow keys move the selection in a grid of `cols` columns; null for any other key or an edge. */
export function movedIndex(key: string, index: number, count: number, cols: number): number | null {
  const step = key === "ArrowRight" ? 1 : key === "ArrowLeft" ? -1 : key === "ArrowDown" ? cols : key === "ArrowUp" ? -cols : 0;
  if (!step) return null;
  const next = index + step;
  return next < 0 || next >= count ? null : next;
}
