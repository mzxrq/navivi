// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ waypoints: [] as any[] }));
vi.mock("../../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: m.waypoints, setWaypoints: vi.fn(), activeWaypointId: null, setActiveWaypointId: vi.fn(), metadata: {}, routeSegments: [], saveProject: vi.fn() }) }));
vi.mock("../../../../src/features/map/components/WaypointItem", () => ({ WaypointItem: ({ wp }: any) => <div>{wp.name}</div> }));
vi.mock("../../../../src/features/map/components/OverviewPanel", () => ({ OverviewPanel: () => null }));
vi.mock("../../../../src/components/ui/LocationSearch", () => ({ LocationSearch: () => null }));
vi.mock("../../../../src/features/map/components/SubCourseSection", () => ({ SubCourseSection: () => null, SUB_LIST: "sub", reorderSub: vi.fn() }));
vi.mock("../../../../src/features/map/hooks/useSegmentElevations", () => ({ SegmentElevationsProvider: ({ children }: any) => children }));

import { Sidebar } from "../../../../src/features/map/components/Sidebar";
import { UIProvider, useUI } from "../../../../src/hooks/useUI";

function Shown() {
  const { editorMode, exportOpen, setExportOpen, setEditorMode } = useUI();
  return (
    <>
      <output>{`${editorMode} ${exportOpen}`}</output>
      <button onClick={() => setExportOpen(false)}>close</button>
      <button onClick={() => setEditorMode("map")}>to map</button>
    </>
  );
}
const show = () => render(<I18nProvider i18n={i18n}><UIProvider><Sidebar /><Shown /></UIProvider></I18nProvider>);
const exportButton = () => screen.getByRole("button", { name: "Export video" }) as HTMLButtonElement;
const shown = () => screen.getByRole("status").textContent;

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  m.waypoints = [{ id: "a", name: "A" }, { id: "b", name: "B" }];
});
afterEach(cleanup);

it("Export video goes to Video with the export window open; closing it stays there", () => {
  show();
  expect(shown()).toBe("map false");
  fireEvent.click(exportButton());
  expect(shown()).toBe("timeline new");
  fireEvent.click(screen.getByText("close"));
  expect(shown()).toBe("timeline false");
});

it("there is nothing to export without stops", () => {
  m.waypoints = [];
  show();
  expect(exportButton().disabled).toBe(true);
});

it("the window does not wait on the map for the next visit to Video", () => {
  show();
  fireEvent.click(exportButton());
  fireEvent.click(screen.getByText("to map"));
  expect(shown()).toBe("map false");
});
