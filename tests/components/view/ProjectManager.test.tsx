// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ log: [] as string[], opens: true }));
vi.mock("../../../src/hooks/useUI", () => ({
  useUI: () => ({
    setCurrentView: (v: string) => m.log.push(`view ${v}`), setEditorMode: (v: string) => m.log.push(`mode ${v}`), setExportOpen: (v: unknown) => m.log.push(`export ${v}`),
    showToast: vi.fn(), setShowAppSettings: vi.fn(),
  }),
}));
vi.mock("../../../src/hooks/useTheme", () => ({ useTheme: () => ({ theme: "light", setTheme: vi.fn() }) }));
const project = { name: "Shirahama", path: "C:/p/shirahama", lastOpened: 1 };
vi.mock("../../../src/hooks/useWorkspace", () => ({
  useWorkspace: () => ({
    recentProjects: [project], setRecentProjects: vi.fn(), settings: {}, updateSettings: vi.fn(), refreshRecentProjects: vi.fn(), createNewProject: vi.fn(), resetWorkspace: vi.fn(),
    loadProject: async (path: string) => (m.log.push(`load ${path}`), m.opens),
  }),
}));

import { ProjectManager } from "../../../src/components/view/ProjectManager";

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  Object.assign(m, { log: [], opens: true });
});
afterEach(cleanup);

const press = async () => {
  render(<I18nProvider i18n={i18n}><ProjectManager /></I18nProvider>);
  fireEvent.click(screen.getByRole("option", { name: /Shirahama/ }));
  fireEvent.click(await screen.findByRole("button", { name: "Export video" }));
};

it("Export video on the start screen opens the project's Video with the export window", async () => {
  await press();
  await waitFor(() => expect(m.log).toEqual(["load C:/p/shirahama", "view editor", "mode timeline", "export new"]));
});

it("stays on the start screen when the project does not open", async () => {
  m.opens = false;
  await press();
  await waitFor(() => expect(m.log).toEqual(["load C:/p/shirahama"]));
});
