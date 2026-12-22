import { describe, expect, it } from "vitest";
import { newStopMode } from "../../src/utils/newStopMode";
import type { ProjectSettings, RouteMode, Waypoint } from "../../src/types";

const wps = (modes: RouteMode[]) => modes.map((routeMode, i) => ({ id: String(i), routeMode })) as Waypoint[];

describe("newStopMode", () => {
  it("uses the project's default when not per stop", () => {
    expect(newStopMode({ default_route_mode: "driving" } as ProjectSettings, wps(["walking"]), 1)).toBe("driving");
    expect(newStopMode({} as ProjectSettings, wps([]), 0)).toBe("walking");
  });
  it("copies the stop before it when per stop", () => {
    const s = { route_mode_per_stop: true, default_route_mode: "walking" } as ProjectSettings;
    expect(newStopMode(s, wps(["walking", "ferry"]), 2)).toBe("ferry");
    expect(newStopMode(s, wps(["walking", "ferry", "driving"]), 1)).toBe("walking");
    expect(newStopMode(s, wps([]), 0)).toBe("walking");
  });
});
