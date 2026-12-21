// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FACTORY_LOOK } from "../../../src/features/editor/cardLook";
import { DEFAULT_CHOICES, newProjectSettings } from "../../../src/components/ui/newProjectSettings";

const ui = vi.hoisted(() => ({ setCurrentView: vi.fn() }));
const ws = vi.hoisted(() => ({ settings: {} as any, updateMetadata: vi.fn(), updateSettings: vi.fn(), resetWorkspace: vi.fn() }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ui }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ws }));
vi.mock("../../../src/hooks/useAssistant", () => ({ useAssistant: () => ({ reset: vi.fn() }) }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn() }));
vi.mock("react-map-gl/mapbox", () => ({ default: () => null }));
vi.mock("../../../src/features/editor/cardLook", async (original) => ({
  ...(await original<typeof import("../../../src/features/editor/cardLook")>()),
  newProjectLook: () => Promise.resolve({ look: "solid", corners: "rounded" }),
}));

import { NewProject } from "../../../src/components/ui/NewProject";

i18n.load("en", {});
i18n.activate("en");

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const renderWindow = () =>
  render(
    <I18nProvider i18n={i18n}>
      <NewProject />
    </I18nProvider>,
  );
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

describe("NewProject", () => {
  it("shows the video choices and not Ferry, Fly or Fast render mode", () => {
    renderWindow();
    for (const name of ["Create project", "Cancel", "Walk", "Drive", "Set per stop", "Classic", "Dark", "Light", "Solid", "Glass", "Minimal", "Bold"])
      expect(screen.getByRole("button", { name })).toBeTruthy();
    for (const group of ["Travel between stops", "Look", "Overview", "Opening", "Narration"]) expect(screen.getByRole("group", { name: group })).toBeTruthy();
    expect(screen.getByText("You can change all of this later in Settings.")).toBeTruthy();
    for (const gone of ["Ferry", "Fly", "Fast render mode"]) expect(screen.queryByText(gone)).toBeNull();
  });

  it("hides the card look for Classic", () => {
    renderWindow();
    press("Classic");
    expect(screen.queryByRole("button", { name: "Glass" })).toBeNull();
    press("Dark");
    expect(screen.getByRole("button", { name: "Glass" })).toBeTruthy();
  });

  it("creates with what newProjectSettings returns for the picks", async () => {
    renderWindow();
    press("Dark");
    press("Glass");
    press("Set per stop");
    press("Route map");
    press("Cinematic");
    press("English");
    press("Create project");
    const expected = newProjectSettings({ ...DEFAULT_CHOICES, travel: "per_stop", look: "dark", overview: "map", opening: "cinematic", narration: "en", cards: { ...FACTORY_LOOK, look: "glass" } });
    await waitFor(() => expect(ws.updateSettings).toHaveBeenCalled());
    expect(ws.updateSettings).toHaveBeenCalledWith(expect.objectContaining({ fps: 30, start_coords: expect.any(Array), ...expected }));
    expect(ws.resetWorkspace).toHaveBeenCalled();
    expect(ui.setCurrentView).toHaveBeenCalledWith("editor");
  });

  it("Classic creates with no hud and the default choices otherwise", () => {
    renderWindow();
    press("Classic");
    press("Create project");
    const settings = ws.updateSettings.mock.calls[0][0];
    expect("hud" in settings && settings.hud === undefined).toBe(true);
    expect(settings).toMatchObject({ default_route_mode: "walking", route_mode_per_stop: false, overview_style: "walk", intro_style: "slideshow", narration_language: "auto" });
  });
});
