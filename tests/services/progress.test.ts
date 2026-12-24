import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { newRun, progressOf } from "../../src/services/progress";

const steps = (...seconds: number[]) => seconds.map((s, i) => ({ id: `s${i}`, seconds: s }));
const none = { expected: 0, took: 0 };

describe("progressOf", () => {
  it("counts seconds, not steps", () => {
    expect(progressOf({ expected: 10, took: 10 }, null, steps(30, 60))).toEqual({ percent: 10, left: 90 });
  });

  it("a running step counts by its time, up to 95 % of its part", () => {
    expect(progressOf(none, { id: "s0", elapsed: 25 }, steps(50, 50))).toEqual({ percent: 25, left: 75 });
    expect(progressOf(none, { id: "s0", elapsed: 500 }, steps(50, 50)).percent).toBe(47);
  });

  it("a step that counts for itself is believed", () => {
    expect(progressOf(none, { id: "s1", elapsed: 1, share: 0.5 }, steps(50, 50)).percent).toBe(25);
  });

  it("the time left follows the pace so far, within reason", () => {
    expect(progressOf({ expected: 10, took: 20 }, null, steps(30)).left).toBe(60);
    expect(progressOf({ expected: 10, took: 500 }, null, steps(30)).left).toBe(90);
    expect(progressOf({ expected: 10, took: 0.1 }, null, steps(30)).left).toBe(15);
  });

  it("never says 100, nor nothing sensible", () => {
    expect(progressOf({ expected: 1000, took: 1000 }, { id: "s0", elapsed: 0, share: 1 }, steps(1)).percent).toBe(99);
    expect(progressOf(none, null, [])).toEqual({ percent: 0, left: 0 });
    expect(progressOf(none, { id: "s0", elapsed: 3 }, steps(0))).toEqual({ percent: 0, left: 0 });
    expect(progressOf(none, null, [{ id: "a", seconds: undefined as never }])).toEqual({ percent: 0, left: 0 });
  });
});

describe("newRun", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("stands still when more work comes up, and the time left grows", () => {
    const run = newRun();
    run.start({ id: "s0", seconds: 50 });
    vi.advanceTimersByTime(50_000);
    run.end(true);
    expect(run.at(steps(0, 50).slice(1))).toEqual({ percent: 50, left: 50 });
    expect(run.at(steps(0, 50, 100).slice(1))).toEqual({ percent: 50, left: 150 });
    run.start({ id: "s1", seconds: 50 });
    vi.advanceTimersByTime(50_000);
    run.end(true);
    expect(run.at(steps(0, 0, 100).slice(2)).percent).toBe(50);
  });

  it("a step that failed is no measure of the pace", () => {
    const run = newRun();
    run.start({ id: "s0", seconds: 100 });
    vi.advanceTimersByTime(1000);
    run.end(false);
    expect(run.at(steps(0, 40).slice(1)).left).toBe(40);
  });
});
