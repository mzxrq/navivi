import { describe, expect, it } from "vitest";
import { eased, keyAt, keyTimes, type Key, pop, retimed, shifted, valueAt, withKey, withoutKey } from "../../../src/features/editor/keyframes";

// The same numbers are in src-python/tests/test_keyframes.py.
describe("the curve between two keyframes", () => {
  it.each([
    [undefined, 0.25, 0.15625],
    ["steady", 0.25, 0.25],
    ["jump", 0.99, 0],
    [[1 / 3, 0, 2 / 3, 1], 0.25, 0.15625],
    [[0.42, 0, 0.58, 1], 0.25, 0.12916],
    [[0.9, 0, 1, 0.1], 0.5, 0.02402],
  ] as const)("%j at %f", (ease, p, want) => {
    expect(eased(ease as never, p)).toBeCloseTo(want, 4);
    expect(eased(ease as never, 0)).toBeCloseTo(0, 6);
  });

  it("Pop starts at nothing, goes past full size and settles", () => {
    expect(pop(0)).toBeCloseTo(0, 6);
    expect(pop(0.6)).toBeGreaterThan(1);
    expect(pop(1)).toBe(1);
  });
});

describe("the value at a time", () => {
  const list: Key[] = [{ t: 1, v: [0, 100] }, { t: 3, v: [10, 200], ease: "steady" }, { t: 5, v: [20, 0] }];
  it("holds before the first and after the last, and moves between", () => {
    expect(valueAt(list, 0)).toEqual([0, 100]);
    expect(valueAt(list, 1)).toEqual([0, 100]);
    expect(valueAt(list, 2)).toEqual([5, 150]);
    expect(valueAt(list, 4)).toEqual([15, 100]);
    expect(valueAt(list, 9)).toEqual([20, 0]);
  });
  it("is nothing without keyframes, and takes the later of two at one time", () => {
    expect(valueAt([], 1)).toBeUndefined();
    expect(valueAt(undefined, 1)).toBeUndefined();
    expect(valueAt([{ t: 1, v: [1] }, { t: 1, v: [2] }], 1)).toEqual([2]);
  });
});

describe("changing keyframes", () => {
  it("sets one in order, or changes the one already there and keeps its curve", () => {
    const one = withKey([{ t: 2, v: [1], ease: "jump" }], 1, [5]);
    expect(one).toEqual([{ t: 1, v: [5] }, { t: 2, v: [1], ease: "jump" }]);
    expect(withKey(one, 2.04, [9])).toEqual([{ t: 1, v: [5] }, { t: 2, v: [9], ease: "jump" }]);
    expect(keyAt(one, 1.96)?.v).toEqual([1]);
    expect(withoutKey(one, 1.02)).toEqual([{ t: 2, v: [1], ease: "jump" }]);
  });
  it("lists every time once, moves the keyframes of one time together, and shifts all", () => {
    const keys = { position: [{ t: 1, v: [0, 0] }, { t: 2, v: [1, 1] }], size: [{ t: 1, v: [1] }] };
    expect(keyTimes(keys)).toEqual([1, 2]);
    expect(keyTimes(undefined)).toEqual([]);
    expect(retimed(keys, 1, 3)).toEqual({ position: [{ t: 2, v: [1, 1] }, { t: 3, v: [0, 0] }], size: [{ t: 3, v: [1] }] });
    expect(retimed(keys, 1, 2).position).toEqual([{ t: 2, v: [0, 0] }]);
    expect(shifted(keys, -1.5)!.position!.map((k) => k.t)).toEqual([-0.5, 0.5]);
    expect(shifted(undefined, 1)).toBeUndefined();
  });
});
