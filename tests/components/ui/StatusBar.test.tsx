// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ ui: {} as any, work: {} as any }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: [{ id: "a" }], metadata: { directory_path: "p" }, versions: [] }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => m.ui }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => m.work, useWorkProgress: () => ({ percent: 10, left: 9 }) }));
vi.mock("../../../src/hooks/useExportTime", () => ({ useExportTime: () => ({ seconds: 60, rough: false, measuring: false }) }));

import { StatusBar } from "../../../src/components/ui/StatusBar";

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  m.ui = { editorMode: "map", isRendering: false, notifications: [], clearNotifications: vi.fn() };
  m.work = { left: [], failed: {}, errors: {}, unlisted: "", stage: { kind: "voice", done: 2, total: 9 } };
});
afterEach(cleanup);
const show = () => render(<I18nProvider i18n={i18n}><StatusBar /></I18nProvider>);

it("tells on the map what is being made", () => {
  show();
  expect(screen.getByText("Generating voices: 2 of 9")).toBeTruthy();
});

it("leaves that to the timeline's own bar in Video", () => {
  m.ui.editorMode = "timeline";
  show();
  expect(screen.queryByText("Generating voices: 2 of 9")).toBeNull();
});
