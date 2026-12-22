const KEY = "navivi_timeline_height";

export const LARGE_TIMELINE = 200;
export const MIN_TIMELINE = 140;
export const MIN_VIDEO = 160;

/** The timeline's height in px. `wanted` null = automatic (`natural`); `room` = what the video and the timeline share. */
export const fitTimeline = (wanted: number | null, natural: number, room: number): number =>
  wanted === null ? natural : Math.round(Math.max(MIN_TIMELINE, Math.min(wanted, room - MIN_VIDEO)));

export function loadTimelineSize(): number | null {
  try {
    const saved = Number(localStorage.getItem(KEY));
    return saved > 0 && Number.isFinite(saved) ? saved : null;
  } catch {
    return null;
  }
}

export function saveTimelineSize(size: number | null): void {
  try {
    if (size === null) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, String(size));
  } catch {
    // not remembered: the size still holds until the app closes
  }
}
