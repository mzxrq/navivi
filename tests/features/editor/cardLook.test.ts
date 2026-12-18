import { beforeEach, describe, expect, it, vi } from "vitest";

const store = vi.hoisted(() => ({ rec: {} as Record<string, unknown> }));
vi.mock("../../../src/services/db", () => ({
  db: { appSettings: {
    get: (k: string) => Promise.resolve(store.rec[k] ?? null),
    set: (k: string, v: unknown) => Promise.resolve(void (store.rec[k] = v)),
  } },
}));

import { FACTORY_LOOK, lookOf, newProjectLook, saveMyLook } from "../../../src/features/editor/cardLook";

beforeEach(() => { store.rec = {}; });

describe("lookOf", () => {
  it("falls back to bold", () => {
    expect(lookOf(undefined)).toEqual({ look: "bold" });
    expect(lookOf({ cards: { look: "neon" } })).toEqual({ look: "bold" });
    expect(lookOf({ cards: "x" })).toEqual({ look: "bold" });
  });
  it("drops bad fields one by one", () => {
    expect(lookOf({ cards: { look: "glass", card: "red", corners: "pill" } })).toEqual({ look: "glass", corners: "pill" });
    expect(lookOf({ cards: { look: "solid", corners: 3, text: "#112233", next: "yes" } })).toEqual({ look: "solid", text: "#112233" });
    expect(lookOf({ cards: { look: "solid", next: { heading: true, previous: "no" } } })).toEqual({ look: "solid", next: { heading: true } });
  });
});

describe("newProjectLook", () => {
  it("is the factory look until a look is saved", async () => {
    expect(await newProjectLook()).toEqual(FACTORY_LOOK);
    await saveMyLook({ look: "glass", card: "#102030" });
    expect(await newProjectLook()).toEqual({ look: "glass", card: "#102030" });
  });
});
