import type { ProjectSettings, Waypoint } from "../types";
import { MODE_ALIAS } from "./legEstimate";

type Rgb = [number, number, number];

/** tuning.DEFAULT_WALK_COLOR. */
export const DEFAULT_WALK_COLOR: Rgb = [30, 136, 255];

const rgb = (value: unknown) => (Array.isArray(value) && value.length >= 3 ? (value.slice(0, 3) as Rgb) : null);

/** The color a walk's video has, by the stop it leaves (helpers.walk_color is the same rule): the stop's, its travel mode's, the project's. */
export function walkColor(stop: Waypoint, settings: ProjectSettings): Rgb {
  const mode = (stop.routeMode || "walking").toLowerCase();
  const perMode = settings.mode_line_colors as Record<string, unknown> | undefined;
  return rgb(stop.lineColor) ?? rgb(perMode?.[MODE_ALIAS[mode] ?? mode]) ?? rgb(settings.line_color) ?? DEFAULT_WALK_COLOR;
}
