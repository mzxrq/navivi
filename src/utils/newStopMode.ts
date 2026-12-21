import type { ProjectSettings, RouteMode, Waypoint } from "../types";

export function newStopMode(settings: ProjectSettings, waypoints: Waypoint[], index: number): RouteMode {
  if (!settings.route_mode_per_stop) return settings.default_route_mode || "walking";
  return waypoints[index - 1]?.routeMode || "walking";
}
