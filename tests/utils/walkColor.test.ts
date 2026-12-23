import { describe, expect, it } from "vitest";
import cases from "../fixtures/walk_colors.json";
import type { ProjectSettings, Waypoint } from "../../src/types";
import { DEFAULT_WALK_COLOR, walkColor } from "../../src/utils/walkColor";

describe("walkColor", () => {
  it.each(cases)("$name", ({ stop, settings, color }) => {
    expect(walkColor(stop as unknown as Waypoint, settings as unknown as ProjectSettings)).toEqual(color ?? DEFAULT_WALK_COLOR);
  });
});
