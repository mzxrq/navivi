// @vitest-environment jsdom
import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ClipStill, clipStill, forgetStills } from "../../../src/features/editor/ClipStill";

// jsdom plays nothing: each video that is opened is noted and answers when the test says so.
let opened: HTMLVideoElement[];
const answer = async (event: "seeked" | "error") => {
  await act(async () => {
    await new Promise((r) => setTimeout(r)); // its turn in the line
    const video = opened[opened.length - 1];
    if (event === "error") video.dispatchEvent(new Event("error"));
    else {
      video.dispatchEvent(new Event("loadeddata"));
      video.dispatchEvent(new Event("seeked"));
    }
    await new Promise((r) => setTimeout(r));
  });
};
const drawn = vi.fn();

beforeEach(() => {
  opened = [];
  forgetStills();
  drawn.mockClear();
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(function (this: HTMLMediaElement) {
    if (this.getAttribute("src")) opened.push(this as HTMLVideoElement);
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: drawn } as never);
});
afterEach(() => vi.restoreAllMocks());

describe("clipStill", () => {
  it("opens one video for two requests of the same picture", async () => {
    const both = [clipStill("a.mp4", 1), clipStill("a.mp4", 1)];
    await answer("seeked");
    const [one, two] = await Promise.all(both);
    expect(opened).toHaveLength(1);
    expect(one).toBeInstanceOf(HTMLCanvasElement);
    expect(two).toBe(one);
  });

  it("opens the next video only when the one before is finished", async () => {
    void clipStill("a.mp4", 1);
    const second = clipStill("b.mp4", 1);
    await act(async () => void (await new Promise((r) => setTimeout(r))));
    expect(opened).toHaveLength(1);
    await answer("seeked");
    expect(opened).toHaveLength(2);
    await answer("seeked");
    expect(await second).toBeInstanceOf(HTMLCanvasElement);
  });

  it("gives nothing for a video that cannot be read, goes on with the next, and tries it again later", async () => {
    const bad = clipStill("bad.mp4", 1);
    const good = clipStill("good.mp4", 1);
    await answer("error");
    expect(await bad).toBeNull();
    await answer("seeked");
    expect(await good).toBeInstanceOf(HTMLCanvasElement);
    void clipStill("bad.mp4", 1);
    await act(async () => void (await new Promise((r) => setTimeout(r))));
    expect(opened).toHaveLength(3);
  });
});

describe("ClipStill", () => {
  it("shows the new picture of a clip whose picture was replaced, never the old one late", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const view = render(<ClipStill url="old.mp4" at={0} />);
    await act(async () => void (await vi.advanceTimersByTimeAsync(300)));
    expect(opened).toHaveLength(1);
    view.rerender(<ClipStill url="new.mp4" at={0} />);
    await act(async () => void (await vi.advanceTimersByTimeAsync(300)));
    await answer("seeked"); // the old one, too late
    const shown = () => drawn.mock.calls.filter(([source]) => source instanceof HTMLCanvasElement).length;
    expect(shown()).toBe(0);
    await answer("seeked");
    expect(shown()).toBe(1);
    vi.useRealTimers();
  });
});
