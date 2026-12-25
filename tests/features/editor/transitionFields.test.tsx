// @vitest-environment jsdom
import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ timeline: null, waypoints: [] }) }));

import { emptyTimeline, type TimelineData } from "../../../src/features/editor/model";
import { TransitionFields } from "../../../src/features/editor/TransitionFields";

const seg = (id: string, over = {}) => ({ id, label: `Clip ${id}`, kind: "custom", video: `${id}.mp4`, videoDuration: 5, trimIn: 0, trimOut: 5, fadeIntoNext: 0, ...over });
let now: TimelineData;
let steps = 0;
function Fields({ start }: { start: TimelineData }) {
  const [t, setT] = useState(start);
  now = t;
  return <TransitionFields timeline={t} id="a" commit={(next) => (steps++, setT(next))} />;
}
const show = (over = {}) =>
  render(<I18nProvider i18n={i18n}><Fields start={{ ...emptyTimeline(), segments: [seg("a", over), seg("b"), seg("c")] } as unknown as TimelineData} /></I18nProvider>);
const pick = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const first = () => [now.segments[0].transition, now.segments[0].fadeIntoNext];

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  steps = 0;
});
afterEach(cleanup);

it("a first transition is half a second long, and another kind keeps the length", () => {
  show();
  expect(screen.getByRole("button", { name: "None" }).getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByRole("slider", { name: "Length" })).toHaveProperty("disabled", true);
  pick("Wipe");
  expect(first()).toEqual(["wipe", 0.5]);
  const length = screen.getByRole("slider", { name: "Length" });
  fireEvent.change(length, { target: { value: "1.2" } });
  fireEvent.keyUp(length);
  expect(first()).toEqual(["wipe", 1.2]);
  pick("Fade");
  expect(first()).toEqual([undefined, 1.2]);
  pick("None");
  expect(first()).toEqual([undefined, 0]);
  expect(steps).toBe(4);
});

it("picking what is there already is no change", () => {
  show({ fadeIntoNext: 0.8 });
  pick("Fade");
  expect(steps).toBe(0);
});

it("goes between all clips, and says which two these are", () => {
  show({ fadeIntoNext: 0.7, transition: "slide" });
  expect(screen.getByText("Between Clip a and Clip b")).toBeTruthy();
  pick("Use between all clips");
  expect(now.segments.map((s) => [s.transition, s.fadeIntoNext])).toEqual([["slide", 0.7], ["slide", 0.7], [undefined, 0]]);
});

it("the last clip has none", () => {
  const { container } = render(<I18nProvider i18n={i18n}><TransitionFields timeline={{ ...emptyTimeline(), segments: [seg("a")] } as unknown as TimelineData} id="a" commit={vi.fn()} /></I18nProvider>);
  expect(container.innerHTML).toBe("");
});
