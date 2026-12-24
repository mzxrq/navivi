let held = false;
const waiting = new Set<() => void>();

function letGo() {
  held = false;
  // After the drag's own handler has put its change into the timeline.
  setTimeout(() => {
    if (held) return;
    waiting.forEach((go) => go());
    waiting.clear();
  }, 0);
}

if (typeof window !== "undefined") {
  window.addEventListener("pointerdown", () => (held = true), true);
  for (const end of ["pointerup", "pointercancel", "blur"]) window.addEventListener(end, letGo, true);
}

/** Resolves when no mouse button, finger or pen is down: a drag commits a copy of the timeline it began with. */
export const pointerReleased = (): Promise<void> => (held ? new Promise((resolve) => waiting.add(resolve)) : Promise.resolve());
