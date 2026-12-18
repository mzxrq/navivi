import { describe, expect, it } from "vitest";
import { latestOnly } from "../../../src/features/editor/useCardRedraw";

describe("latestOnly", () => {
  it("runs one at a time and once more for the latest value", async () => {
    const started: number[] = [];
    let active = 0;
    let most = 0;
    const gates: (() => void)[] = [];
    const run = latestOnly<number>(async (v: number) => {
      started.push(v);
      most = Math.max(most, ++active);
      await new Promise<void>((r) => gates.push(r));
      active--;
    }, 1);
    run(1.25);
    run(1.5);
    run(1.25);
    run(1.5); // arrives while 1.25 runs
    await Promise.resolve();
    expect(started).toEqual([1.25]);
    gates.shift()!();
    await new Promise((r) => setTimeout(r, 0));
    expect(started).toEqual([1.25, 1.5]);
    gates.shift()!();
    await new Promise((r) => setTimeout(r, 0));
    expect(started).toEqual([1.25, 1.5]);
    expect(most).toBe(1);
  });
});
