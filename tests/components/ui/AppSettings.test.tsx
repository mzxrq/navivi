// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const ui = { showAppSettings: true, setShowAppSettings: vi.fn(), currentView: "editor" };
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ui }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ settings: {}, setIsDirty: vi.fn() }) }));
vi.mock("../../../src/services/db", () => ({ db: { appSettings: { get: () => Promise.resolve([]), set: () => Promise.resolve() } } }));
vi.mock("../../../src/components/view/ProjectSettingsModal", () => ({
  OpenProjectSettings: ({ group }: { group: string }) => <p>group:{group}</p>,
}));
for (const [file, name] of [
  ["settings/GeneralTab", "GeneralTab"], ["settings/AppearanceTab", "AppearanceTab"], ["settings/ApiKeysTab", "ApiKeysTab"],
  ["settings/AiModelsTab", "AiModelsTab"], ["settings/AddonsTab", "AddonsTab"], ["settings/PronunciationTab", "PronunciationTab"],
  ["setup/ComponentsChecklist", "ComponentsChecklist"], ["AboutPanel", "AboutPanel"],
]) vi.doMock(`../../../src/components/ui/${file}`, () => ({ [name]: () => <p>{name}</p> }));

import { emitAppEvent } from "../../../src/utils/appEvents";

i18n.load("en", {});
i18n.activate("en");
afterEach(cleanup);

const show = async () => {
  const { AppSettings } = await import("../../../src/components/ui/AppSettings");
  render(<I18nProvider i18n={i18n}><AppSettings /></I18nProvider>);
};

describe("AppSettings", () => {
  it("lists the open project's groups under This video, and 'project' opens the first", async () => {
    ui.currentView = "editor";
    await show();
    expect(screen.getByText("This video")).toBeTruthy();
    act(() => emitAppEvent("open-app-settings-tab", "project"));
    expect(screen.getByText("group:video")).toBeTruthy();
    for (const [name, id] of [["Route and map", "route"], ["Pace and camera", "pace"], ["Photos and cards", "photos"], ["Overview and outro", "overview"], ["Voice and subtitles", "voice"], ["Page layout", "layout"]]) {
      fireEvent.click(screen.getByRole("tab", { name }));
      expect(screen.getByText(`group:${id}`)).toBeTruthy();
    }
  });

  it("has no project groups outside the editor", async () => {
    ui.currentView = "title_screen";
    await show();
    expect(screen.queryByText("This video")).toBeNull();
    expect(screen.queryByRole("tab", { name: "Route and map" })).toBeNull();
    act(() => emitAppEvent("open-app-settings-tab", "project"));
    expect(screen.getByText("GeneralTab")).toBeTruthy();
  });
});
