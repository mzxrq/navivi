import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { newRun, progressOf, secondsOf } from "../../src/services/progress";

const steps = (...seconds: number[]) => seconds.map((s, i) => ({ id: `s${i}`, seconds: s }));
const none = { expected: 0, took: 0 };

describe("progressOf", () => {
  it("counts seconds, not steps", () => {
    expect(progressOf({ expected: 10, took: 10 }, [], steps(30, 60))).toEqual({ percent: 10, left: 90 });
  });

  it("a running step counts by its time, up to 95 % of its part", () => {
    expect(progressOf(none, [{ id: "s0", elapsed: 25 }], steps(50, 50))).toEqual({ percent: 25, left: 75 });
    expect(progressOf(none, [{ id: "s0", elapsed: 500 }], steps(50, 50)).percent).toBe(47);
  });

  it("a step that counts for itself is believed", () => {
    expect(progressOf(none, [{ id: "s1", elapsed: 1, share: 0.5 }], steps(50, 50)).percent).toBe(25);
  });

  it("the time left follows the pace so far, by how much of the work that was", () => {
    expect(progressOf({ expected: 90, took: 180 }, [], steps(10)).left).toBe(19);
    expect(progressOf({ expected: 10, took: 20 }, [], steps(90)).left).toBe(99);
    expect(progressOf({ expected: 10, took: 5000 }, [], steps(30)).left).toBe(90);
  });

  it("parts that were there already do not make the long one after them look half done", () => {
    // A real run: 105 s of clips took 8 s, then 341 s of walks and 395 s more.
    const { percent, left } = progressOf({ expected: 109, took: 19 }, [{ id: "s0", elapsed: 170 }], steps(341, 395));
    expect(percent).toBe(35);
    expect(left).toBeGreaterThan(450);
  });

  it("never says 100, nor nothing sensible", () => {
    expect(progressOf({ expected: 1000, took: 1000 }, [{ id: "s0", elapsed: 0, share: 1 }], steps(1)).percent).toBe(99);
    expect(progressOf(none, [], [])).toEqual({ percent: 0, left: 0 });
    expect(progressOf(none, [{ id: "s0", elapsed: 3 }], steps(0))).toEqual({ percent: 0, left: 0 });
    expect(progressOf(none, [], [{ id: "a", seconds: undefined as never }])).toEqual({ percent: 0, left: 0 });
  });
});

describe("two lanes at once", () => {
  const two = [{ id: "v", seconds: 40, lane: "voice" }, { id: "w", seconds: 30, lane: "picture" }, { id: "x", seconds: 30, lane: "picture" }, { id: "export", seconds: 20 }];

  it("take as long as the longer one, and what comes after them", () => {
    expect(secondsOf(two)).toBe(80);
    expect(secondsOf(steps(30, 60))).toBe(90);
  });

  it("both count while they run", () => {
    const { percent, left } = progressOf(none, [{ id: "v", elapsed: 20 }, { id: "w", elapsed: 15 }], two);
    expect(percent).toBe(29); // 35 of 120
    expect(left).toBe(65);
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

  it("ends one of two steps by its name", () => {
    const run = newRun();
    run.start({ id: "s0", seconds: 50 });
    run.start({ id: "s1", seconds: 100 });
    vi.advanceTimersByTime(50_000);
    run.end(true, "s0");
    expect(run.at(steps(0, 100).slice(1)).percent).toBe(66);
    run.end(true);
    expect(run.at(steps(0, 0, 50).slice(2)).percent).toBe(75);
  });

  it("a step that failed is no measure of the pace", () => {
    const run = newRun();
    run.start({ id: "s0", seconds: 100 });
    vi.advanceTimersByTime(1000);
    run.end(false);
    expect(run.at(steps(0, 40).slice(1)).left).toBe(40);
  });
});
