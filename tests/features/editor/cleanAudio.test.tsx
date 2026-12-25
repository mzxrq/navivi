// @vitest-environment jsdom
import { useState } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const { ask, toast } = vi.hoisted(() => ({ ask: vi.fn(), toast: vi.fn() }));
vi.mock("../../../src/services/sidecar", () => ({ callSidecarUtility: ask }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ metadata: { directory_path: "P" } }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: toast }) }));

import { emptyTimeline, heardSounds, layout, mergeRender, toManifest, type Sound, type TimelineData } from "../../../src/features/editor/model";
import { asHeard, useCleanAudio } from "../../../src/features/editor/cleanAudio";
import { SoundLevels } from "../../../src/features/editor/SoundLevels";

const sound = (id: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.wav`, label: id, track: 0, start: 0, trimIn: 0, length: 6, duration: 6, volume: 1, ...over });
const film = (...sounds: Sound[]): TimelineData => ({ ...emptyTimeline(), segments: [{ id: "a", label: "a", kind: "custom", video: "a.mp4", videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0 }], sounds });

let now: TimelineData;
let played: string[] = [];
let set: (t: TimelineData) => void;
function Editor({ start }: { start: TimelineData }) {
  const [t, setT] = useState(start);
  now = t;
  set = setT;
  const cleaned = useCleanAudio("P", t);
  played = asHeard(heardSounds(t, layout(t).placed), cleaned, "P").map((s) => s.path);
  return <>{t.sounds!.map((s) => <SoundLevels key={s.id} timeline={t} id={s.id} commit={setT} />)}</>;
}
const show = (...sounds: Sound[]) => render(<I18nProvider i18n={i18n}><Editor start={film(...sounds)} /></I18nProvider>);
const toggle = () => screen.queryByRole("switch", { name: "Noise reduction" });
let answer: (reply: unknown) => Promise<void>;
beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  toast.mockClear();
  ask.mockReset().mockImplementation(() => new Promise((done) => (answer = async (reply) => act(async () => done(reply)))));
});
afterEach(cleanup);

it("is there for own recordings, not for generated voices or songs", () => {
  show(sound("v", { role: "voice" }), sound("m", { role: "music", track: -2 }));
  expect(toggle()).toBeNull();
  cleanup();
  show(sound("mine"));
  expect(toggle()).toBeTruthy();
  cleanup();
  show(sound("film", { role: "clip" }));
  expect(toggle()).toBeTruthy();
  expect(ask).not.toHaveBeenCalled();
});

it("plays the recording until the cleaned one is there, and again at once when it is off", async () => {
  show(sound("mine"));
  fireEvent.click(toggle()!);
  expect(now.sounds![0].clean).toBe(true);
  expect(ask.mock.calls).toEqual([["clean_audio", { project: "P", sources: ["mine.wav"] }]]);
  expect(screen.getByText("Generating")).toBeTruthy();
  expect(played).toEqual(["mine.wav"]);
  await answer({ success: true, files: { "mine.wav": "c/mine-1.flac" }, errors: {} });
  expect(screen.queryByText("Generating")).toBeNull();
  expect(played).toEqual(["c/mine-1.flac"]);
  fireEvent.click(toggle()!);
  expect(played).toEqual(["mine.wav"]);
  fireEvent.click(toggle()!);
  expect(played).toEqual(["c/mine-1.flac"]);
  expect(ask).toHaveBeenCalledTimes(1);
});

it("a project that opens asks again, as a recording may have been replaced", async () => {
  show(sound("mine", { clean: true }));
  await answer({ success: true, files: { "mine.wav": "c/mine-1.flac" }, errors: {} });
  cleanup();
  show(sound("mine", { clean: true }));
  expect(ask).toHaveBeenCalledTimes(2);
  await answer({ success: true, files: { "mine.wav": "c/mine-2.flac" }, errors: {} });
  expect(played).toEqual(["c/mine-2.flac"]);
});

it("another file in its place is cleaned too", async () => {
  show(sound("mine", { clean: true }));
  await answer({ success: true, files: { "mine.wav": "c/mine-1.flac" }, errors: {} });
  act(() => set(film(sound("mine", { clean: true, path: "new.wav" }))));
  expect(played).toEqual(["new.wav"]);
  expect(ask.mock.calls[1][1].sources).toEqual(["new.wav"]);
});

it("says once why it failed, is off then, and tries again when it is switched on", async () => {
  show(sound("mine"));
  fireEvent.click(toggle()!);
  await answer({ success: true, files: {}, errors: { "mine.wav": "no sound" } });
  expect(toast.mock.calls.map((c) => c[0])).toEqual(["The noise could not be reduced: no sound"]);
  expect(toggle()!.getAttribute("aria-checked")).toBe("false");
  expect(played).toEqual(["mine.wav"]);
  fireEvent.click(toggle()!);
  expect(ask).toHaveBeenCalledTimes(2);
  await answer({ success: false, error: "Python is missing" });
  expect(toast).toHaveBeenLastCalledWith("The noise could not be reduced: Python is missing", "error");
});

it("is in the export's list, and stays after a new render", () => {
  const t = film(sound("mine", { clean: true }), sound("x"));
  expect((toManifest("p", t) as any).sounds.map((s: any) => s.clean)).toEqual([true, undefined]);
  const own = film(sound("o", { role: "clip", follows: true, start: undefined, link: { clip: "a", at: 0 }, clean: true }));
  const fresh = film(sound("n", { ...own.sounds![0], id: "n", clean: undefined }));
  expect(mergeRender(own, fresh).sounds![0].clean).toBe(true);
});
