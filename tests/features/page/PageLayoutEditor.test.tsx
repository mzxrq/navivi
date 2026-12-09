// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const workspace = vi.hoisted(() => ({ updateSettings: vi.fn(), settings: {} as any, metadata: { directory_path: "C:/p" } }));
const hudFile = vi.hoisted(() => ({ readHud: vi.fn(), writeHud: vi.fn() }));
const sidecar = vi.hoisted(() => ({
  callSidecar: vi.fn(async (mode: string) =>
    mode === "components_list"
      ? { success: true, components: [{ id: "gauge", name: "Gauge", label: "Gauge", width: 0.4, height: 0.6, settings: { color: { type: "text", default: "#fff", label: "Color" } } }] }
      : { success: true, styles: ["default"] }),
}));
vi.mock("../../../src/services/sidecar", () => sidecar);
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => workspace }));
vi.mock("../../../src/services/projectfs/hudJson", () => hudFile);

import { PageLayoutEditor } from "../../../src/features/page/PageLayoutEditor";

i18n.load("en", {});
i18n.activate("en");

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  workspace.settings = {};
});

const open = () => render(<I18nProvider i18n={i18n}><PageLayoutEditor onClose={() => {}} /></I18nProvider>);
const frame = () => screen.getByTestId("page-frame");

describe("PageLayoutEditor", () => {
  it("adds the side-by-side sections, then saves them to the project's settings", async () => {
    hudFile.readHud.mockResolvedValue(null);
    open();
    await waitFor(() => expect(hudFile.readHud).toHaveBeenCalled());

    fireEvent.click(screen.getByText("Pictures beside leg video"));
    expect(frame().textContent).toContain("Pictures");
    expect(frame().textContent).toContain("Leg video");

    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(workspace.updateSettings).toHaveBeenCalled());
    const { layout } = workspace.updateSettings.mock.calls[0][0];
    expect(layout.pages.leg.sections.map((s: any) => s.kind)).toEqual(["pic", "leg_video"]);
    expect(layout.pages.stop).toBeUndefined();
    expect(hudFile.writeHud).not.toHaveBeenCalled(); // no hud.json: nothing to write
  });

  it("keeps a layout per page, and the overview takes banners only", async () => {
    hudFile.readHud.mockResolvedValue({ theme: "sea" });
    open();
    await waitFor(() => expect(hudFile.readHud).toHaveBeenCalled());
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
    expect(hudFile.writeHud.mock.calls[0][1].layout.custom1.on).toBe("overview");
  });

  it("serves an older flat layout to the leg and the stop page", async () => {
    workspace.settings = { layout: { sections: [{ id: "pic", kind: "pic", x: 0, y: 0, w: 1, h: 1, z: 0 }] } };
    hudFile.readHud.mockResolvedValue(null);
    open();
    await waitFor(() => expect(hudFile.readHud).toHaveBeenCalled());
    expect(frame().textContent).toContain("Pictures");
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(frame().textContent).toContain("Pictures");
  });

  it("undoes an edit", async () => {
    hudFile.readHud.mockResolvedValue(null);
    open();
    await waitFor(() => expect(hudFile.readHud).toHaveBeenCalled());
    fireEvent.click(screen.getByText("Pictures section"));
    expect(frame().textContent).toContain("Pictures");

    fireEvent.click(screen.getByLabelText("Undo"));

    expect(frame().textContent).not.toContain("Pictures");
  });

  it("needs a themed look for banners, and writes them into hud.json when there is one", async () => {
    hudFile.readHud.mockResolvedValue({ theme: "sea", layout: { title: { x: 40 } } });
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));

    fireEvent.click(add);
    fireEvent.click(screen.getByText("Save"));

    await waitFor(() => expect(hudFile.writeHud).toHaveBeenCalled());
    const [dir, hud] = hudFile.writeHud.mock.calls[0];
    expect(dir).toBe("C:/p");
    expect(hud.theme).toBe("sea");
    expect(hud.layout.title).toEqual({ x: 40 });
    expect(hud.layout.custom1).toMatchObject({ anchor: "top-left", scale: 1 });
  });

  it("edits a banner's items and writes them into hud.json", async () => {
    hudFile.readHud.mockResolvedValue({ theme: "sea" });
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
    await waitFor(() => expect(hudFile.writeHud).toHaveBeenCalled());
    const items = hudFile.writeHud.mock.calls[0][1].layout.custom1.items;
    expect(items.map((i: any) => i.type)).toEqual(["counter", "text"]);
    expect(items[0].source).toBe("distance_left");
  });

  it("adds an add-on component to a banner with its settings", async () => {
    hudFile.readHud.mockResolvedValue({ theme: "sea" });
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(add);
    fireEvent.click(screen.getByText("Edit items"));

    fireEvent.click(await screen.findByText("Gauge", { selector: "button" }));
    fireEvent.change(await screen.findByDisplayValue("#fff"), { target: { value: "#f00" } });
    fireEvent.click(screen.getByText("Done"));
    fireEvent.click(screen.getByText("Save"));

    await waitFor(() => expect(hudFile.writeHud).toHaveBeenCalled());
    expect(hudFile.writeHud.mock.calls[0][1].layout.custom1.items).toEqual([
      expect.objectContaining({ type: "component:gauge", w: 0.4, h: 0.6, settings: { color: "#f00" } })]);
  });

  it("cancelling the items dialog keeps the banner as it was", async () => {
    hudFile.readHud.mockResolvedValue({ theme: "sea" });
    open();
    const add = await screen.findByText("Banner", { selector: "button" });
    await waitFor(() => expect((add as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(add);
    fireEvent.click(screen.getByText("Edit items"));
    fireEvent.click(screen.getByText("Text", { selector: "button" }));

    fireEvent.click(screen.getByText("Cancel", { selector: "[role=dialog] button" }));

    expect(screen.getByTestId("page-frame").textContent).not.toContain("Banner (1)");
  });

  it("disables Banner without a hud.json", async () => {
    hudFile.readHud.mockResolvedValue(null);
    open();
    await waitFor(() => expect(hudFile.readHud).toHaveBeenCalled());
    expect((screen.getByText("Banner", { selector: "button" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
