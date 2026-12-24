// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ work: {} as any, waypoints: [] as any[], regenerate: vi.fn(), setWaypoints: vi.fn(), setIsDirty: vi.fn() }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => m.work, regenerateParts: m.regenerate }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: m.waypoints, setWaypoints: m.setWaypoints, setIsDirty: m.setIsDirty }) }));

import { RegenerateDialog } from "../../../src/features/editor/RegenerateDialog";

const job = (id: string, seconds: number) => ({ id, kind: id.split(":")[0], state: "ready", key: "k", seconds });
const onClose = vi.fn();
const show = () => render(<I18nProvider i18n={i18n}><RegenerateDialog onClose={onClose} /></I18nProvider>);
const box = (name: string) => screen.getByRole("checkbox", { name });
const go = () => screen.getByRole("button", { name: "Regenerate" }) as HTMLButtonElement;

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.clearAllMocks();
  m.waypoints = [{ id: "a", name: "A" }, { id: "b", name: "B" }];
  m.work = { jobs: [job("voice:stop:0", 120), job("voice:stop:1", 120), job("walk:1", 60), job("clip:0", 300), job("intro", 60)] };
});
afterEach(cleanup);

it("makes the chosen kinds again and tells how long that takes", () => {
  show();
  expect(go().disabled).toBe(true);
  fireEvent.click(box("Voiceover"));
  expect(screen.getByText("About 4 min to make")).toBeTruthy();
  fireEvent.click(box("Photo clips"));
  expect(screen.getByText("About 9 min to make")).toBeTruthy();
  fireEvent.click(go());
  expect(m.regenerate).toHaveBeenCalledWith(["voice", "clip"]);
  expect(onClose).toHaveBeenCalled();
});

it("Select all takes every row, and gives them back", () => {
  show();
  fireEvent.click(screen.getByRole("button", { name: "Select all" }));
  fireEvent.click(go());
  expect(m.regenerate).toHaveBeenCalledWith(["voice", "walk", "clip", "cards"]);
  fireEvent.click(screen.getByRole("button", { name: "Keep all" }));
  expect(go().disabled).toBe(true);
});

it("a kind the video does not have is not offered, and locked voices don't count", () => {
  m.work.jobs = [job("voice:stop:0", 120), job("voice:stop:1", 120), job("walk:1", 60)];
  m.waypoints[0].lockNarrationAudio = true;
  show();
  expect(screen.queryByRole("checkbox", { name: "Photo clips" })).toBeNull();
  fireEvent.click(box("Voiceover"));
  expect(screen.getByText("About 2 min to make")).toBeTruthy();
});

it("locks every stop's narration", () => {
  show();
  fireEvent.click(screen.getByRole("switch", { name: "Lock all narration audio" }));
  const next = m.setWaypoints.mock.calls[0][0](m.waypoints);
  expect(next.every((w: any) => w.lockNarrationAudio)).toBe(true);
  expect(m.setIsDirty).toHaveBeenCalledWith(true);
});
