import { describe, expect, it } from "vitest";
import cases from "../../fixtures/photo_board.json";
import { FACTORY_BOARD, LEGACY_BOARD, readBoard } from "../../../src/features/editor/photoBoard";
import type { ProjectSettings } from "../../../src/types";

describe("readBoard", () => {
  it.each(cases)("$name", ({ settings, expected }) => {
    expect(readBoard(settings as ProjectSettings)).toEqual(expected);
  });

  it("legacy and factory differ only in where Powered by sits", () => {
    expect(readBoard({} as ProjectSettings)).toEqual(LEGACY_BOARD);
    expect(FACTORY_BOARD.powered_by.place).toBe("footer");
    expect({ ...FACTORY_BOARD, powered_by: LEGACY_BOARD.powered_by }).toEqual(LEGACY_BOARD);
  });

  it.each([[null], [undefined], [[]], ["text"], [5]])("non-object settings %j give the legacy board", (bad) => {
    expect(readBoard(bad as unknown as ProjectSettings)).toEqual(LEGACY_BOARD);
  });

  it.each([[NaN], [Infinity], [-Infinity]])("non-finite %j counts as bad input", (bad) => {
    const settings = { photo_board: { layers: { photos: { duration: bad, start: bad, gap: bad } } } } as unknown as ProjectSettings;
    expect(readBoard(settings)).toEqual(LEGACY_BOARD);
  });
});
