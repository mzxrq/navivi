// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const { ask, toast, commit, close } = vi.hoisted(() => ({ ask: vi.fn(), toast: vi.fn(), commit: vi.fn(), close: vi.fn() }));
vi.mock("../../../src/services/sidecar", () => ({ callSidecarUtility: ask }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: toast }) }));

import { MagicCutDialog } from "../../../src/features/editor/MagicCutDialog";
import { emptyTimeline, type Segment, type Sound, type TimelineData } from "../../../src/features/editor/model";
import type { Selection } from "../../../src/features/editor/TimelinePane";

const clip = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ...over });
const own = (id: string, path = `${id}.mp4`): Sound => ({ id: `s-${id}`, path, label: id, track: 0, role: "clip", follows: true, link: { clip: id, at: 0 }, trimIn: 0, length: 10, duration: 10, volume: 1 });
const film = (segments: Segment[], sounds: Sound[]): TimelineData => ({ ...emptyTimeline(), segments, sounds });
const show = async (timeline: TimelineData, scope: Selection = null) => act(async () => void render(<I18nProvider i18n={i18n}><MagicCutDialog {...{ timeline, scope, commit }} projectDir="P" onClose={close} /></I18nProvider>));
const button = () => screen.getByRole("button", { name: "Magic cut" }) as HTMLButtonElement;
const slide = (name: string, value: string) => {
  fireEvent.change(screen.getByRole("slider", { name }), { target: { value } });
  fireEvent.keyUp(screen.getByRole("slider", { name }));
};

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  for (const f of [ask, toast, commit, close]) f.mockReset();
  ask.mockResolvedValue({ success: true, silences: [{ start: 2, end: 3 }, { start: 5, end: 7 }] });
});
afterEach(cleanup);

it("says how much it will cut, follows the sliders, and cuts in one change", async () => {
  await show(film([clip("a"), clip("b")], [own("a"), own("b", "a.mp4")]));
  expect(ask.mock.calls).toEqual([["silences", { path: "P/a.mp4", longer: 0.1 }]]); // each file once
  expect(screen.getByText("Whole video")).toBeTruthy();
  expect(screen.getByText("4 pauses, 4.8 s shorter")).toBeTruthy();
  slide("Pauses longer than", "1.5");
  expect(screen.getByText("2 pauses, 3.4 s shorter")).toBeTruthy();
  slide("Shorten to", "1");
  expect(screen.getByText("2 pauses, 2.0 s shorter")).toBeTruthy();
  expect(commit).not.toHaveBeenCalled();
  fireEvent.click(button());
  expect(commit).toHaveBeenCalledTimes(1);
  expect(commit.mock.calls[0][0].segments).toHaveLength(4);
  expect(close).toHaveBeenCalled();
});

it("cuts in the selected clip only, and names it", async () => {
  await show(film([clip("Harbor"), clip("b")], [own("Harbor"), own("b")]), { type: "segment", id: "Harbor" });
  expect(ask).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Harbor")).toBeTruthy();
  expect(screen.getByText("2 pauses, 2.4 s shorter")).toBeTruthy();
});

it("has nothing to press when there are none, also when a file can't be read", async () => {
  ask.mockResolvedValue({ success: false, error: "no sound" });
  await show(film([clip("a")], [own("a")]));
  expect(screen.getByText("No long pauses found")).toBeTruthy();
  expect(button().disabled).toBe(true);
  expect(toast).toHaveBeenCalledWith("no sound", "error");
});

it("waits for the files, and says that the overview is left out only when it is", async () => {
  ask.mockReturnValue(new Promise(() => {}));
  const note = "The course overview is left out, because its cards follow the voice.";
  await show(film([clip("a")], [own("a")]));
  expect(screen.getByText("Loading…")).toBeTruthy();
  expect(button().disabled).toBe(true);
  expect(screen.queryByText(note)).toBeNull();
  cleanup();
  await show(film([clip("a", { kind: "overview" })], [{ ...own("a"), role: "voice", follows: undefined }]));
  expect(screen.getByText(note)).toBeTruthy();
});
