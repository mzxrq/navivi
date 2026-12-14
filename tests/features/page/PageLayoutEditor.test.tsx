// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const workspace = vi.hoisted(() => ({ updateSettings: vi.fn(), settings: {} as any, metadata: {} as any }));
const sidecar = vi.hoisted(() => ({
  callSidecar: vi.fn(async (mode: string) =>
    mode === "components_list"
      ? { success: true, components: [{ id: "gauge", name: "Gauge", label: "Gauge", width: 0.4, height: 0.6, settings: { color: { type: "text", default: "#fff", label: "Color" } } }] }
      : { success: true, styles: ["default"] }),
}));
const dialog = vi.hoisted(() => ({ open: vi.fn(), save: vi.fn() }));
const fs = vi.hoisted(() => ({ readTextFile: vi.fn(), writeTextFile: vi.fn() }));
const store = vi.hoisted(() => ({ get: vi.fn(async (): Promise<unknown> => null), set: vi.fn(async () => {}) }));
vi.mock("../../../src/services/db", () => ({ db: { appSettings: store } }));
vi.mock("../../../src/hooks/useAddons", () => ({ useAddons: () => [] }));
vi.mock("@tauri-apps/plugin-dialog", () => dialog);
vi.mock("@tauri-apps/plugin-fs", () => fs);
vi.mock("../../../src/services/sidecar", () => sidecar);
vi.mock("@tauri-apps/api/path", () => ({ join: async (...parts: string[]) => parts.join("/") }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => workspace }));

import { PageLayoutEditor } from "../../../src/features/page/PageLayoutEditor";

i18n.load("en", {});
i18n.activate("en");

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  workspace.settings = {};
});

const open = (onClose = () => {}) => render(<I18nProvider i18n={i18n}><PageLayoutEditor onClose={onClose} /></I18nProvider>);
const frame = () => screen.getByTestId("page-frame");

describe("PageLayoutEditor", () => {
  it("adds the side-by-side sections, then saves them to the project's settings", async () => {
    open();

    fireEvent.click(screen.getByText("Pictures beside leg video"));
    expect(frame().textContent).toContain("Pictures");
    expect(frame().textContent).toContain("Leg video");

    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const { layout } = workspace.updateSettings.mock.calls[0][0];
    expect(layout.pages.leg.sections.map((s: any) => s.kind)).toEqual(["pic", "leg_video"]);
    expect(layout.pages.stop).toBeUndefined();
    expect(workspace.updateSettings.mock.calls[0][0]).not.toHaveProperty("hud"); // a classic project: no look to write
  });

  it("keeps a layout per page, and the overview takes banners only", async () => {
    workspace.settings = { ...workspace.settings, hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByText("Pictures section")); // on the Leg tab
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(frame().textContent).not.toContain("Pictures"); // the stop page has its own
    fireEvent.click(screen.getByRole("button", { name: "Overview" }));
    expect((screen.getByText("Pictures section", { selector: "button" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByText("Banner", { selector: "button" }));
    fireEvent.click(screen.getByRole("button", { name: "Leg" }));
    expect(frame().textContent).not.toContain("Banner"); // an overview banner

    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(Object.keys(workspace.updateSettings.mock.calls[0][0].layout.pages)).toEqual(["leg"]);
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout.custom1.on).toBe("overview");
  });

  it("serves an older flat layout to the leg and the stop page", async () => {
    workspace.settings = { layout: { sections: [{ id: "pic", kind: "pic", x: 0, y: 0, w: 1, h: 1, z: 0 }] } };
    open();
    expect(frame().textContent).toContain("Pictures");
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(frame().textContent).toContain("Pictures");
  });

  it("saves edits over the user's own template, and leaves it alone after save as new", async () => {
    const stored = () => (store.set.mock.calls[store.set.mock.calls.length - 1] as any)[1] as { name: string; text: string }[];
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    fireEvent.change(screen.getByLabelText("New template name"), { target: { value: "Mine" } });
    fireEvent.click(screen.getByText("Save as new"));
    await waitFor(() => expect(store.set).toHaveBeenCalledTimes(1));
    expect(stored().map((o) => o.name)).toEqual(["Mine"]);

    fireEvent.click(screen.getByText("Leg video section"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(stored()).toHaveLength(1);
    expect(stored()[0].text).toContain("leg_video");
  });

  it("deletes the user's own template after asking", async () => {
    open();
    const trash = screen.getByRole("button", { name: "Delete layout template" }) as HTMLButtonElement;
    expect(trash.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("New template name"), { target: { value: "Gone" } });
    fireEvent.click(screen.getByRole("button", { name: "Save as new" }));
    await waitFor(() => expect(trash.disabled).toBe(false));
    fireEvent.click(trash);
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(store.set).toHaveBeenLastCalledWith("page_layout_templates", []));
    await waitFor(() => expect((screen.getByRole("combobox", { name: "Layout template" }) as HTMLInputElement).value).toBe(""));
  });

  it("still saves over that template after the editor is reopened on the same layout", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByText("Banner", { selector: "button" }));
    fireEvent.change(screen.getByLabelText("New template name"), { target: { value: "Mine" } });
    fireEvent.click(screen.getByText("Save as new"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const [saved] = (store.set.mock.calls[store.set.mock.calls.length - 1] as any)[1];

    cleanup();
    store.get.mockResolvedValueOnce([saved]);
    workspace.settings = workspace.updateSettings.mock.calls[0][0];
    open();
    await waitFor(() => expect((screen.getByRole("combobox", { name: "Layout template" }) as HTMLInputElement).value).toBe("Mine"));
  });

  it("undoes an edit", async () => {
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    expect(frame().textContent).toContain("Pictures");

    fireEvent.click(screen.getByLabelText("Undo"));

    expect(frame().textContent).not.toContain("Pictures");
  });

  it("needs a themed look for banners, and saves them into the settings' hud when there is one", async () => {
    workspace.settings = { ...workspace.settings, hud: { theme: "sea", layout: { title: { x: 40 } } } };
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));

    fireEvent.click(add);
    fireEvent.click(screen.getByText("Save"));

    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const { hud } = workspace.updateSettings.mock.calls[0][0];
    expect(hud.theme).toBe("sea");
    expect(hud.layout.title).toEqual({ x: 40 });
    expect(hud.layout.custom1).toMatchObject({ anchor: "top-left", scale: 1 });
  });

  it("edits a banner's items and saves them into the settings' hud", async () => {
    workspace.settings = { ...workspace.settings, hud: { theme: "sea" } };
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(add);

    fireEvent.click(screen.getByText("Edit items"));
    const canvas = screen.getByTestId("banner-canvas");
    fireEvent.click(screen.getByText("Counter", { selector: "button" }));
    fireEvent.click(screen.getByText("Text", { selector: "button" }));
    expect(canvas.textContent).toContain("2.0 km");
    fireEvent.click(screen.getByText("Done"));
    expect(screen.getByTestId("page-frame").textContent).toContain("Banner (2)");

    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const items = workspace.updateSettings.mock.calls[0][0].hud.layout.custom1.items;
    expect(items.map((i: any) => i.type)).toEqual(["counter", "text"]);
    expect(items[0].source).toBe("distance_left");
  });

  it("adds an add-on component to a banner with its settings", async () => {
    workspace.settings = { ...workspace.settings, hud: { theme: "sea" } };
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(add);
    fireEvent.click(screen.getByText("Edit items"));

    fireEvent.click(await screen.findByText("Gauge", { selector: "button" }));
    fireEvent.change(await screen.findByDisplayValue("#fff"), { target: { value: "#f00" } });
    fireEvent.click(screen.getByText("Done"));
    fireEvent.click(screen.getByText("Save"));

    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout.custom1.items).toEqual([
      expect.objectContaining({ type: "component:gauge", w: 0.4, h: 0.6, settings: { color: "#f00" } })]);
  });

  it("cancelling the items dialog keeps the banner as it was", async () => {
    workspace.settings = { ...workspace.settings, hud: { theme: "sea" } };
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(add);
    fireEvent.click(screen.getByText("Edit items"));
    fireEvent.click(screen.getByText("Text", { selector: "button" }));

    fireEvent.click(screen.getByText("Cancel", { selector: "[role=dialog] button" }));

    expect(screen.getByTestId("page-frame").textContent).not.toContain("Banner (1)");
  });

  it("disables Banner for a classic project", async () => {
    open();
    expect((screen.getByText("Banner", { selector: "button" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("the leg video's own cards", () => {
  it("can be hidden, leaving only the person's banners", async () => {
    workspace.settings = { hud: { theme: "sea", layout: { next: { scale: 1.1 } } } };
    open();
    fireEvent.click(await screen.findByRole("switch", { name: "Built-in leg cards" }));
    fireEvent.click(screen.getByText("Save"));

    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const { layout } = workspace.updateSettings.mock.calls[0][0].hud;
    expect(layout.next).toEqual({ scale: 1.1, show: false }); // its other settings stay
    expect(["leg_banner", "leg_rail", "remaining"].map((n) => layout[n].show)).toEqual([false, false, false]);
    expect(layout.compass).toBeUndefined(); // its own element
  });

  it("stay off with the compass on the page, and a single hidden card stays hidden", async () => {
    const off = { show: false };
    const layout = { next: off, leg_banner: off, leg_rail: off, remaining: off, compass: { anchor: "top-left", x: 900, y: 120 } };
    workspace.settings = { hud: { theme: "sea", layout } };
    const { unmount } = open();
    expect((await screen.findByRole("switch", { name: "Built-in leg cards" })).getAttribute("aria-checked")).toBe("false");
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout).toEqual(layout);
    unmount();

    workspace.updateSettings.mockClear();
    workspace.settings = { hud: { theme: "sea", layout: { next: off } } };
    open();
    fireEvent.click(await screen.findByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout).toEqual({ next: off });
  });

  it("are left alone when the switch is not touched", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(await screen.findByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout).toEqual({});
  });
});

describe("the compass", () => {
  it("is its own element on the leg page, at the theme's default place, and can be hidden", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    const compass = await screen.findByText("Compass", { selector: "[data-testid=page-frame] span" });
    fireEvent.mouseDown(compass);
    fireEvent.keyDown(window, { key: "Delete" });
    fireEvent.click(screen.getByText("Save"));

    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout.compass).toMatchObject({ show: false });
  });

  it("is left as it was when nobody touched it", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    await screen.findByText("Compass", { selector: "[data-testid=page-frame] span" });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].hud.layout.compass).toBeUndefined();
  });
});

describe("leaving the editor", () => {
  it("closes at once when nothing changed", () => {
    const onClose = vi.fn();
    open(onClose);
    fireEvent.click(screen.getByText("Cancel"));
    expect(onClose).toHaveBeenCalled();
  });

  it("asks before dropping edits, and Keep editing stays", () => {
    const onClose = vi.fn();
    open(onClose);
    fireEvent.click(screen.getByText("Pictures section"));
    fireEvent.click(screen.getByText("Cancel"));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Keep editing"));
    expect(screen.queryByText("Discard your changes?")).toBeNull();
    fireEvent.click(screen.getByText("Cancel"));
    fireEvent.click(screen.getByText("Discard"));
    expect(onClose).toHaveBeenCalled();
  });
});

describe("hints", () => {
  it("says why a disabled Add row is off, and draws the built-in cards as ghosts", () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(screen.getByText("Compass", { selector: "button" }).closest("span")?.getAttribute("title")).toBe("The compass belongs to the leg page.");
    fireEvent.click(screen.getByRole("button", { name: "Leg" }));
    expect(frame().textContent).toContain("Next stop");
    fireEvent.click(screen.getByText("Pictures section"));
    expect(frame().textContent).not.toContain("Next stop"); // with sections the leg video carries no cards
  });
});

describe("shapes", () => {
  const saved = async () => {
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    return workspace.updateSettings.mock.calls[0][0].hud.layout.custom1;
  };
  const banner = () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByText("Banner", { selector: "button" }));
  };

  it("gives a banner the picked shape", async () => {
    banner();
    fireEvent.click(screen.getByRole("button", { name: "Circle" }));
    expect((await saved()).shape).toEqual({ kind: "ellipse" });
  });

  it("moves one corner of a polygon with the arrow keys", async () => {
    banner();
    fireEvent.click(screen.getByRole("button", { name: "Polygon" }));
    fireEvent.keyDown(screen.getByRole("button", { name: "Corner 1" }), { key: "ArrowRight" });
    expect((await saved()).shape.points[0]).toEqual([0.51, 0]);
  });
});

describe("paint", () => {
  it("saves a section's tint and the page background", async () => {
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    fireEvent.click(screen.getByRole("switch", { name: "Tint" }));
    fireEvent.click(screen.getByRole("switch", { name: "Page background" }));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const { leg } = workspace.updateSettings.mock.calls[0][0].layout.pages;
    expect(leg.sections[0].paint.tint).toEqual({ color: "#000000", from: "bottom", size: 0.4, strength: 0.6 });
    expect(leg.background).toEqual({ color: "#000000" });
  });
});

describe("preview", () => {
  it("asks the video's renderer for the unsaved layout", async () => {
    workspace.metadata = { directory_path: "C:/p" };
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    await waitFor(() => expect(sidecar.callSidecar).toHaveBeenCalledWith("layout_preview", expect.objectContaining({ page: "leg", hud: null })), { timeout: 2000 });
    expect(screen.queryByTestId("page-frame")).toBeNull();
    workspace.metadata = {};
  });
});

describe("HTML decoration", () => {
  it("imports a file into the banner and shows it with scripts off", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    dialog.open.mockResolvedValueOnce("C:/deco.html");
    fs.readTextFile.mockResolvedValueOnce("<b>deco</b>");
    open();
    fireEvent.click(screen.getByText("Banner", { selector: "button" }));
    fireEvent.click(screen.getByText("Import HTML decoration…"));
    await waitFor(() => expect(frame().querySelector("iframe")?.getAttribute("srcdoc")).toContain("<b>deco</b>"));
    expect(frame().querySelector("iframe")!.getAttribute("sandbox")).toBe("");
  });
});

describe("arranging boxes", () => {
  const press = (key: string, shiftKey = false) => fireEvent.keyDown(document.body, { key, shiftKey });
  const saved = async () => {
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    return workspace.updateSettings.mock.calls[0][0];
  };
  const addBanner = () => fireEvent.click(screen.getByText("Banner", { selector: "button" }));

  it("nudges the selected box 1% with the arrows, 5% with Shift", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    addBanner(); // at 3%, 3%
    press("ArrowRight");
    press("ArrowDown", true);
    const { custom1 } = (await saved()).hud.layout;
    expect([custom1.x, custom1.y]).toEqual([43, 48]); // 4% of 1066.67, 8% of 600
  });

  it("duplicates a banner and sends the copy behind the first", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    addBanner();
    fireEvent.click(screen.getByText("Duplicate banner"));
    fireEvent.click(screen.getByText("Send back"));
    const { layout } = (await saved()).hud;
    expect(Object.keys(layout)).toEqual(["custom2", "custom1"]); // layout order is paint order
    expect(layout.custom2.x).toBeGreaterThan(layout.custom1.x);
  });

  it("brings a section forward", async () => {
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    fireEvent.click(screen.getByText("Leg video section"));
    fireEvent.click(screen.getByText("Send back"));
    const { sections } = (await saved()).layout.pages.leg;
    expect(Object.fromEntries(sections.map((s: any) => [s.id, s.z]))).toEqual({ leg1: 0, pic1: 1 });
  });

  it("copies the leg page to the stop page, once however often it is pressed", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    addBanner();
    fireEvent.click(screen.getByText("Copy to Stop page"));
    fireEvent.click(screen.getByText("Copy to Stop page"));
    const { layout, hud } = await saved();
    expect(layout.pages.stop.sections.map((s: any) => s.kind)).toEqual(["pic"]);
    expect(Object.values(hud.layout).map((e: any) => e.on ?? "legs")).toEqual(["legs", "stops"]);
  });
});

describe("a page per stop kind", () => {
  it("keeps stop-by banners off the normal view, so both can sit in the same place", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByRole("button", { name: "Normal" }));
    fireEvent.click(screen.getByText("Banner", { selector: "button" }));
    fireEvent.click(screen.getByRole("button", { name: "Stop-by" }));
    expect(frame().textContent).not.toContain("Banner");
    fireEvent.click(screen.getByText("Banner", { selector: "button" }));
    expect(frame().textContent!.match(/Banner/g)).toHaveLength(1);

    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const { custom1, custom2 } = workspace.updateSettings.mock.calls[0][0].hud.layout;
    expect([custom1.kinds, custom2.kinds]).toEqual([["normal"], ["stopby"]]);
    expect([custom1.x, custom1.y]).toEqual([custom2.x, custom2.y]);
  });
});

describe("layers and exact position", () => {
  const addBanner = () => fireEvent.click(screen.getByText("Banner", { selector: "button" }));
  const saved = async () => {
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    return workspace.updateSettings.mock.calls[0][0];
  };
  const rows = () => screen.getAllByRole("listitem").map((li) => li.querySelector("button[aria-pressed]")!.textContent);

  it("lists the page front first, and picks, hides and locks from the list", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    fireEvent.click(screen.getByText("Pictures section"));
    addBanner();
    addBanner();
    expect(rows()).toEqual(["Compass", "Banner 2", "Banner 1", "Pictures 1"]);

    fireEvent.click(screen.getAllByRole("button", { name: "Hide on the board" })[3]);
    expect(frame().textContent).not.toContain("Pictures");

    fireEvent.click(screen.getByRole("button", { name: "Banner 1" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Lock" })[2]);
    fireEvent.keyDown(document.body, { key: "ArrowRight" });
    fireEvent.keyDown(document.body, { key: "Delete" });
    const { hud, layout } = await saved();
    expect(hud.layout.custom1.x).toBe(32); // still at 3%
    expect(layout.pages.leg.sections).toHaveLength(1); // hiding is for the board only
  });

  it("types a position and aligns to the frame", async () => {
    workspace.settings = { hud: { theme: "sea" } };
    open();
    addBanner(); // 36% x 13%
    const x = screen.getByLabelText("X");
    fireEvent.change(x, { target: { value: "25" } });
    fireEvent.blur(x);
    fireEvent.click(screen.getByRole("button", { name: "Align bottom" }));
    const { custom1 } = (await saved()).hud.layout;
    expect([custom1.x, custom1.y]).toEqual([267, 522]); // 25% of 1066.67, 87% of 600
  });
});

describe("choosing the crop area", () => {
  it("moves the frame over the picture and saves where it ends up", async () => {
    open();
    fireEvent.click(screen.getByText("Pictures section")); // half the frame both ways: same shape as the source
    fireEvent.click(screen.getByText("Choose crop area…"));
    fireEvent.click(screen.getByText("Zoom in")); // now smaller than the picture, so it can move
    fireEvent.keyDown(screen.getByRole("button", { name: "Crop area" }), { key: "ArrowRight" });
    fireEvent.click(screen.getByText("Done"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    expect(workspace.updateSettings.mock.calls[0][0].layout.pages.leg.sections[0].crop).toEqual({ x: 0.55, y: 0.5, zoom: 1.25 });
  });
});
