// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { LaneHead, laneName } from "../../../src/features/editor/LaneHead";
import { emptyTimeline, type TimelineData } from "../../../src/features/editor/model";

const commit = vi.fn();
const sounds = [{ id: "m", path: "bgm.mp3", label: "bgm", track: -2, role: "music", start: 0, trimIn: 0, length: 5, duration: 60, volume: 1 }];
const seg = { id: "a", label: "a", kind: "route", video: "a.mp4", videoDuration: 5, trimIn: 0, trimOut: 5, fadeIntoNext: 0 };
const line = (over = {}) => ({ ...emptyTimeline(), segments: [seg], sounds, ...over }) as unknown as TimelineData;
const show = (key: string, t = line()) => render(<I18nProvider i18n={i18n}><LaneHead timeline={t} lane={key} commit={commit} onRemoveClips={vi.fn()} onDragStart={vi.fn()} /></I18nProvider>);
const names = () => screen.getAllByRole("button").map((b) => b.getAttribute("aria-label"));

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  commit.mockClear();
});
afterEach(cleanup);

it("names the lanes by what they hold, and numbers a second one", () => {
  const card = { id: "c", kind: "card", segmentId: "a", card: { name: "next" }, track: 1 };
  const t = line({ overlays: [card], layers: { video: 3, text: 2, subtitle: 2, audio: 2 } });
  const all = ["clips", "voice", "music", "credit", "text:0", "text:1", "subtitle:0", "subtitle:1", "video:0", "video:1", "video:2", "audio:0", "audio:1"];
  expect(all.map((k) => laneName(t, k))).toEqual([
    "Video", "Voice", "Music", "Photo credits", "Titles", "Titles 2", "Subtitles", "Subtitles 2", "Custom", "Cards", "Custom 2", "Added audio", "Added audio 2",
  ]);
  expect(laneName(line({ layers: { video: 2 } }), "video:1")).toBe("Custom 2");
});

it("a picture lane hides, a sound lane mutes, Video does both", () => {
  show("subtitle:0");
  expect(names()).toEqual(["Hide Subtitles", "Delete layer Subtitles"]);
  cleanup();
  show("music");
  expect(names()).toEqual(["Mute Music", "Delete layer Music"]);
  cleanup();
  show("clips");
  expect(names()).toEqual(["Hide Video", "Mute Video", "Delete layer Video"]);
});

it("the button turns the lane off, and says it can be turned on again", () => {
  show("music");
  fireEvent.click(screen.getByRole("button", { name: "Mute Music" }));
  expect(commit.mock.calls[0][0].off).toEqual(["music"]);
  cleanup();
  show("clips", line({ off: ["clips", "clips:sound"] }));
  expect(names().slice(0, 2)).toEqual(["Show Video", "Unmute Video"]);
  fireEvent.click(screen.getByRole("button", { name: "Unmute Video" }));
  expect(commit.mock.calls[1][0].off).toEqual(["clips"]);
});
