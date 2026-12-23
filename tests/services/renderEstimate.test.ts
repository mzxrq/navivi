import { i18n } from "@lingui/core";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { estimateFor, estimateLabel, type RenderEstimate } from "../../src/services/renderEstimate";

vi.mock("../../src/services/sidecar", () => ({ callSidecar: vi.fn() }));

const estimate = (low: number, high: number, extra: Partial<RenderEstimate> = {}): RenderEstimate => ({
  low_seconds: low, high_seconds: high, total_seconds: (low + high) / 2,
  stages: { route: 60, tts: 0, intro: 120, export: 60 },
  full_seconds: 1000, full_low_seconds: 1000, full_high_seconds: 1000,
  full_stages: { route: 500, tts: 300, intro: 140, export: 60 },
  nothing_new: false, needs_speed_test: false, ...extra,
});

beforeEach(() => i18n.loadAndActivate({ locale: "en", messages: {} }));

describe("estimateLabel", () => {
  it.each([
    [840, 840, "About 14 min to make"],
    [600, 700, "About 11 min to make"],
    [600, 1200, "About 10 to 20 min to make"],
    [700, 1500, "About 10 to 25 min to make"],
    [200, 430, "About 3 to 7 min to make"],
    [3000, 4800, "About 50 min to 1 h 20 min to make"],
    [30, 60, "About 1 min to make"],
  ])("%i to %i s reads %s", (low, high, text) => {
    expect(estimateLabel(estimate(low, high))).toBe(text);
  });

  it("says when nothing is left to make", () => {
    expect(estimateLabel(estimate(200, 200, { nothing_new: true }))).toBe("Nothing new to make");
  });
});

describe("estimateFor", () => {
  it("counts everything when all is made again, also in an unchanged project", () => {
    expect(estimateLabel(estimateFor(estimate(240, 240, { nothing_new: true }), "all"))).toBe("About 17 min to make");
  });

  it("counts a deleted group in full and the others as they are", () => {
    const e = estimateFor(estimate(240, 240, { nothing_new: true }), ["route"]);
    expect(e.stages).toEqual({ route: 500, tts: 0, intro: 120, export: 60 });
    expect(e.total_seconds).toBe(680);
    expect(estimateLabel(e)).toBe("About 11 min to make");
  });

  it("keeps the range of a PC that never rendered", () => {
    const e = estimateFor(estimate(168, 360, { full_low_seconds: 700, full_high_seconds: 1500 }), ["route"]);
    expect(Math.round(e.low_seconds)).toBe(476);
    expect(Math.round(e.high_seconds)).toBe(1020);
  });

  it("leaves it alone when nothing is deleted", () => {
    const e = estimate(240, 240, { nothing_new: true });
    expect(estimateFor(e, [])).toBe(e);
  });
});
