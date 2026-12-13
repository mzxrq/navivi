import type { RouteSegment } from "../types";

/** Legs still being routed, and legs no router could answer. */
export const routeState = (segments: RouteSegment[]) => ({
  pending: segments.some((s) => s.mode === "calculating"),
  failed: segments.filter((s) => s.failed).length,
});
