import { i18n } from "@lingui/core";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { estimateFor, formatDuration, isMeasured, type RenderEstimate } from "../../src/services/renderEstimate";

vi.mock("../../src/services/sidecar", () => ({ callSidecar: vi.fn() }));

const estimate = (low: number, high: number, extra: Partial<RenderEstimate> = {}): RenderEstimate => ({
  low_seconds: low, high_seconds: high, total_seconds: (low + high) / 2,
  stages: { route: 60, tts: 0, intro: 120, export: 60 },
  full_seconds: 1000, full_low_seconds: 1000, full_high_seconds: 1000,
  full_stages: { route: 500, tts: 300, intro: 140, export: 60 },
  nothing_new: false, needs_speed_test: false, ...extra,
});

beforeEach(() => i18n.loadAndActivate({ locale: "en", messages: {} }));

it.each([[30, "1 min"], [650, "11 min"], [3600, "1 h"], [4800, "1 h 20 min"]])("%i s reads %s", (seconds, text) => {
  expect(formatDuration(seconds)).toBe(text);
});

it("is rough while the range is wide", () => {
  expect(isMeasured(estimate(600, 700))).toBe(true);
  expect(isMeasured(estimate(600, 1200))).toBe(false);
});

describe("estimateFor", () => {
  it("counts everything when all is made again, also in an unchanged project", () => {
    expect(estimateFor(estimate(240, 240, { nothing_new: true }), "all")).toMatchObject({ total_seconds: 1000, nothing_new: false });
  });

  it("counts a deleted group in full and the others as they are", () => {
    const e = estimateFor(estimate(240, 240, { nothing_new: true }), ["route"]);
    expect(e.stages).toEqual({ route: 500, tts: 0, intro: 120, export: 60 });
    expect(e.total_seconds).toBe(680);
    expect(e.nothing_new).toBe(false);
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
