// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

import { useClipDelete } from "../../../src/features/editor/DeleteAudioDialog";
import { LaneHead } from "../../../src/features/editor/LaneHead";
import { ContextMenu } from "../../../src/components/ui/ContextMenu";
import { emptyTimeline, type Segment, type Sound, type TimelineData } from "../../../src/features/editor/model";

const clip = (id: string): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0 });
const voice = (id: string, on: string): Sound => ({ id, path: `${id}.wav`, label: id, track: -1, role: "voice", link: { clip: on, at: 1 }, trimIn: 0, length: 6, duration: 6, volume: 1 });
const made: TimelineData = {
  ...emptyTimeline(),
  segments: [clip("a"), clip("b"), clip("c")],
  sounds: [voice("v", "a"), voice("w", "b")],
  subtitles: [{ id: "s", voice: "v", start: 0, end: 2, text: "Hello" }],
};

const commit = vi.fn();
let remove: (ids: string[]) => void;
let latest: { current: TimelineData };
function Host() {
  latest = useRef(made);
  const clips = useClipDelete(latest, commit);
  remove = clips.remove;
  return <>{clips.question}<LaneHead timeline={latest.current} lane="clips" commit={commit} onRemoveClips={clips.remove} onDragStart={vi.fn()} /></>;
}
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const sent = (): TimelineData => commit.mock.calls[0][0];

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  commit.mockClear();
  render(<I18nProvider i18n={i18n}><Host /><ContextMenu /></I18nProvider>);
});
afterEach(cleanup);

describe("deleting a clip", () => {
  it("without audio linked to it asks nothing", () => {
    act(() => remove(["c"]));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(sent().segments.map((s) => s.id)).toEqual(["a", "b"]);
  });

  it("with audio asks first, starting on Cancel, and Cancel or Escape changes nothing", () => {
    act(() => remove(["a"]));
    expect(screen.getByText("Delete the audio too?")).toBeTruthy();
    expect(screen.getByText("This clip has audio linked to it.")).toBeTruthy();
    expect(document.activeElement!.textContent).toBe("Cancel");
    press("Cancel");
    act(() => remove(["a"]));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(commit).not.toHaveBeenCalled();
  });

  it("deletes both in one change", () => {
    act(() => remove(["a"]));
    press("Delete both");
    expect(commit).toHaveBeenCalledTimes(1);
    expect(sent().segments.map((s) => s.id)).toEqual(["b", "c"]);
    expect(sent().sounds!.map((s) => s.id)).toEqual(["w"]);
    expect(sent().subtitles).toEqual([]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("or the clip only: its audio stays at its second", () => {
    act(() => remove(["a"]));
    press("Delete the clip only");
    expect(sent().sounds![0]).toMatchObject({ id: "v", start: 1 });
    expect(sent().subtitles).toHaveLength(1);
  });

  it("answers for the timeline as it is by then", () => {
    act(() => remove(["a"]));
    latest.current = { ...made, segments: [...made.segments, clip("d")] };
    press("Delete both");
    expect(sent().segments.map((s) => s.id)).toEqual(["b", "c", "d"]);
  });
});

it("the whole Video lane asks once, for all its clips", () => {
  press("Delete layer Video");
  fireEvent.click(screen.getByText(/^Delete Video and everything on it/));
  expect(commit).not.toHaveBeenCalled();
  expect(screen.getByText("2 clips have audio linked to them.")).toBeTruthy();
  press("Delete the clips only");
  expect(sent().segments).toEqual([]);
  expect(sent().sounds).toHaveLength(2);
});
