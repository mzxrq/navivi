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
vi.mock("../../../src/services/sidecar", () => sidecar);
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
    expect(["leg_banner", "compass", "leg_rail", "remaining"].map((n) => layout[n].show)).toEqual([false, false, false, false]);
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
