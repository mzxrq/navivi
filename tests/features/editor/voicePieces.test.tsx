// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ log: [] as string[], shared: [] as unknown, fail: false, settings: {} as Record<string, unknown> }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p }));
vi.mock("@tauri-apps/api/path", () => ({ join: async (...p: string[]) => p.join("/") }));
vi.mock("@tauri-apps/plugin-fs", () => ({ readTextFile: async () => JSON.stringify({ pieces: [{ text: "三段壁へ。", takes: ["a.wav"] }] }), rename: vi.fn(), writeTextFile: vi.fn() }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: (text: string) => m.log.push(`toast ${text}`) }) }));
vi.mock("../../../src/hooks/useWorkspace", () => ({
  useWorkspace: () => ({
    settings: m.settings,
    updateSettings: (over: object) => (Object.assign(m.settings, over), m.log.push("settings")),
    saveProject: async () => void m.log.push("save"),
  }),
}));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ refreshWork: async () => void m.log.push("look") }));
vi.mock("../../../src/services/db", () => ({
  db: { appSettings: { get: async () => m.shared, set: async (_: string, v: unknown) => { if (m.fail) throw new Error("locked"); m.shared = v; m.log.push("shared"); } } },
}));

import { VoicePiecesDialog } from "../../../src/features/editor/VoicePiecesDialog";

Element.prototype.scrollIntoView = () => undefined; // not in jsdom
const show = () => render(<I18nProvider i18n={i18n}><VoicePiecesDialog dir="C:/p" title="Voice" sources={[{ file: "a" }]} busy={new Set()} onClose={vi.fn()} /></I18nProvider>);
const fix = async (word: string, reading: string) => {
  fireEvent.change(await screen.findByLabelText("Word"), { target: { value: word } });
  fireEvent.change(screen.getByLabelText("Reading"), { target: { value: reading } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
};

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  Object.assign(m, { log: [], shared: [], fail: false, settings: { pronunciation_dictionary: [{ word: "三段壁", reading: "みだんかべ", auto: true }, { word: "白浜", reading: "しらはま" }] } });
});
afterEach(cleanup);

it("a misread word goes to the project's dictionary as the user's own, and the voices are looked at again", async () => {
  show();
  await fix(" 三段壁 ", "さんだんべき");
  await waitFor(() => expect(m.log).toEqual(["settings"])); // the background work sees a changed setting by itself
  expect(m.settings.pronunciation_dictionary).toEqual([{ word: "三段壁", reading: "さんだんべき" }, { word: "白浜", reading: "しらはま" }]);
  expect(screen.getByText(/三段壁 → さんだんべき/)).toBeTruthy();
  expect((screen.getByLabelText("Word") as HTMLInputElement).value).toBe("");
});

it("for all projects it goes to the shared one, which reaches the voices with a save", async () => {
  m.shared = [{ word: "熊野", reading: "くまの" }];
  show();
  fireEvent.click(await screen.findByRole("combobox", { name: "Where to save" }));
  fireEvent.click(await screen.findByRole("option", { name: "All projects" }));
  await fix("三段壁", "さんだんべき");
  await waitFor(() => expect(m.log).toEqual(["shared", "save", "look"]));
  expect(m.shared).toEqual([{ word: "熊野", reading: "くまの" }, { word: "三段壁", reading: "さんだんべき" }]);
});

it("a fix that could not be saved says so and stays typed", async () => {
  m.fail = true;
  show();
  fireEvent.click(await screen.findByRole("combobox", { name: "Where to save" }));
  fireEvent.click(await screen.findByRole("option", { name: "All projects" }));
  await fix("三段壁", "さんだんべき");
  await waitFor(() => expect(m.log.join()).toContain("toast"));
  expect((screen.getByLabelText("Word") as HTMLInputElement).value).toBe("三段壁");
});
