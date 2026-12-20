import { describe, expect, it } from "vitest";
import { clearMargin, type CardBox } from "../../src/utils/cardClearance";

// The same rows as src-tauri/src-python/tests/test_card_clearance.py
const CASES: ["top" | "middle" | "bottom", number, number, CardBox[], number][] = [
  ["bottom", 75, 60, [], 75],
  ["bottom", 75, 60, [[1500, 950, 400, 116]], 1080 - 950 + 16],
  ["bottom", 75, 60, [[1650, 950, 250, 116]], 75],
  ["bottom", 75, 60, [[1500, 950, 400, 116], [1500, 820, 400, 110]], 1080 - 820 + 16],
  ["bottom", 75, 60, [[300, 40, 1300, 1000]], 75],
  ["top", 75, 60, [[100, 40, 600, 120]], 40 + 120 + 16],
  ["middle", 0, 60, [[0, 500, 1920, 100]], 0],
];

describe("clearMargin", () => {
  it.each(CASES)("%s margin %i block %i", (position, marginV, blockH, cards, expected) => {
    expect(clearMargin(position, marginV, blockH, cards)).toBe(expected);
  });
});
