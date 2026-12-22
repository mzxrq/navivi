// @vitest-environment jsdom
import { createRoot } from "react-dom/client";
import { act } from "react";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ settings: {} as Record<string, unknown>, dir: "", update: vi.fn(), dirty: vi.fn(), call: vi.fn(async (): Promise<unknown> => ({ success: false, error: "x" })), broken: false, stage: vi.fn() }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn() }) }));
vi.mock("../../../src/hooks/useWorkspace", () => ({
  useWorkspace: () => ({ settings: m.settings, metadata: { directory_path: m.dir }, updateSettings: m.update, setIsDirty: m.dirty }),
}));
vi.mock("../../../src/services/db", () => ({ db: { appSettings: { get: async () => null, set: vi.fn() } } }));
vi.mock("../../../src/services/sidecar", () => ({ callSidecar: m.call, runStage: m.stage }));
vi.mock("@tauri-apps/api/path", () => ({ join: async (...p: string[]) => p.join("/") }));
vi.mock("../../../src/features/editor/PhotoBoardPreview", () => ({ PhotoBoardPreview: () => { if (m.broken) throw new Error("board"); return <i id="preview" />; } }));

import { PhotoBoardPanel } from "../../../src/features/editor/PhotoBoardPanel";
import { mergeSpecLayers } from "../../../src/features/editor/photoBoard";
import { DEFAULT_CHOICES, newProjectSettings } from "../../../src/components/ui/newProjectSettings";

i18n.loadAndActivate({ locale: "en", messages: {} });
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const show = () => {
  document.body.innerHTML = "";
  const el = document.createElement("div");
  document.body.append(el);
  act(() => createRoot(el).render(<I18nProvider i18n={i18n}><PhotoBoardPanel start={0} length={5} /></I18nProvider>));
};
const click = (text: string) => act(() => ([...document.querySelectorAll("button")].find((b) => b.textContent === text) as HTMLButtonElement).click());
const sent = () => (m.update.mock.calls[m.update.mock.calls.length - 1][0] as { photo_board: { layers: Record<string, Record<string, unknown>> } }).photo_board.layers;
const rowInput = (label: string) =>
  [...document.querySelectorAll("span")].find((s) => s.textContent === label)!.parentElement!.querySelector("input") as HTMLInputElement;
const typeInto = (input: HTMLInputElement, value: string) => {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  act(() => { set.call(input, value); input.dispatchEvent(new Event("input", { bubbles: true })); });
  act(() => { input.focus(); input.blur(); });
};

Element.prototype.scrollIntoView = () => undefined; // jsdom has none
beforeEach(() => { m.dir = ""; m.broken = false; m.call.mockClear(); m.stage.mockClear(); m.update.mockReset(); m.dirty.mockReset(); m.settings = {}; });

describe("PhotoBoardPanel", () => {
  it("picking Drop for Photos saves it and keeps the other layers", () => {
    m.settings = { photo_board: { layers: { stamp: { hidden: true } } } };
    show();
    act(() => (document.querySelector("[role=combobox][aria-label='Animation in']") as HTMLElement).click());
    act(() => ([...document.querySelectorAll("[role=option]")].find((o) => o.textContent === "Drop") as HTMLElement).click());
    expect(sent()).toEqual({ stamp: { hidden: true }, photos: { in: "drop" } });
    expect(m.dirty).toHaveBeenCalledWith(true);
  });

  it("Starts 99 saves 60", () => {
    show();
    typeInto(rowInput("Starts"), "99");
    expect(sent().photos.start).toBe(60);
  });

  it("Reset removes the layer's entry and keeps an empty layers object", () => {
    m.settings = { photo_board: { layers: { photos: { in: "drop" } } } };
    show();
    click("Reset");
    expect(m.update).toHaveBeenCalledWith({ photo_board: { layers: {} } });
  });

  it("shows Place only for Powered by", () => {
    show();
    expect(document.body.textContent).not.toContain("Footer");
    click("Powered by");
    expect(document.body.textContent).toContain("Footer");
    click("Footer");
    expect(sent().powered_by.place).toBe("footer");
  });

  it("shows One after another for photos and trails only", () => {
    show();
    expect(document.body.textContent).toContain("One after another");
    click("Totals stamp");
    expect(document.body.textContent).not.toContain("One after another");
  });
});

describe("PhotoBoardPanel spec", () => {
  it("asks for the spec once through the read-only mode, never runStage", async () => {
    m.dir = "/proj";
    await act(async () => show());
    expect(m.call).toHaveBeenCalledTimes(1);
    expect(m.call).toHaveBeenCalledWith("photo_board_spec", { job_config: "/proj/job_config.json" });
    expect(m.stage).not.toHaveBeenCalled();
  });

  it("a failed request offers Try again, which asks again", async () => {
    m.dir = "/proj";
    await act(async () => show());
    expect(document.querySelector("[role=alert]")).not.toBeNull();
    m.call.mockResolvedValueOnce({ success: true, spec: { layers: {} } });
    await act(async () => click("Try again"));
    expect(document.querySelector("[role=alert]")).toBeNull();
    expect(document.querySelector("#preview")).not.toBeNull();
  });

  it("a preview that throws leaves the rest of the panel working", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    m.dir = "/proj";
    m.broken = true;
    m.call.mockResolvedValue({ success: true, spec: { layers: {} } });
    await act(async () => show());
    expect(document.querySelector("[role=alert]")).not.toBeNull();
    click("Totals stamp");
    expect(document.body.textContent).toContain("Animation in");
    m.broken = false;
    await act(async () => click("Try again"));
    expect(document.querySelector("#preview")).not.toBeNull();
    m.call.mockResolvedValue({ success: false, error: "x" });
  });
});

describe("photo board settings", () => {
  it("a new project puts Powered by in the footer", () => {
    expect(newProjectSettings({ ...DEFAULT_CHOICES, cards: {} as never }).photo_board).toEqual({ layers: { powered_by: { place: "footer" } } });
  });

  it("overlays only the fields the user set onto the spec's layers", () => {
    const specLayers = { photos: { in: "pop", duration: 0.35, start: 0.3, gap: 2 } } as never;
    const merged = mergeSpecLayers(specLayers, { photo_board: { layers: { photos: { duration: 99 } } } } as never);
    expect(merged.photos).toMatchObject({ in: "pop", duration: 10, start: 0.3, gap: 2 });
  });
});
