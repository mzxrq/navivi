// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const setFullscreen = vi.fn<(on: boolean) => Promise<void>>();
vi.mock("@tauri-apps/api/window", () => ({ getCurrentWindow: () => ({ setFullscreen }) }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (f: string) => f }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ settings: {}, waypoints: [] }) }));

import { i18n } from "@lingui/core";
import { emptyTimeline } from "../../../src/features/editor/model";
import { Preview } from "../../../src/features/editor/Preview";
import { player } from "../../../src/features/editor/player";
import { fullScreen, keyAllowedInFullScreen, useFullScreen } from "../../../src/features/editor/fullScreen";

i18n.loadAndActivate({ locale: "en", messages: {} });

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  setFullscreen.mockReset().mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
});
afterEach(async () => {
  cleanup();
  await fullScreen.exit();
});

const Shown = () => <span data-testid="on">{String(useFullScreen())}</span>;
const preview = (timeline = emptyTimeline()) => <Preview timeline={timeline} projectDir="C:/p" selection={null} onSelect={() => {}} commit={() => {}} large={false} onToggleLarge={() => {}} walks={[]} makingWalks={[]} onNeedWalk={() => {}} />;

describe("full screen", () => {
  it("fills the screen, and exit returns", async () => {
    render(<Shown />);
    await act(() => fullScreen.enter());
    expect(setFullscreen).toHaveBeenLastCalledWith(true);
    expect(screen.getByTestId("on").textContent).toBe("true");
    await act(() => fullScreen.exit());
    expect(setFullscreen).toHaveBeenLastCalledWith(false);
    expect(screen.getByTestId("on").textContent).toBe("false");
  });

  it("still fills the window when the system refuses", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => undefined);
    setFullscreen.mockRejectedValue(new Error("no"));
    await fullScreen.enter();
    expect(fullScreen.on).toBe(true);
  });

  it("takes the window out of full screen when the page starts, as a reload forgets that it was on", async () => {
    expect(fullScreen.on).toBe(false);
    await fullScreen.start();
    expect(setFullscreen).toHaveBeenCalledExactlyOnceWith(false);
    setFullscreen.mockRejectedValue(new Error("no window"));
    vi.spyOn(console, "warn").mockImplementation(() => undefined);
    await fullScreen.start();
  });

  it("does not ask the window again when it is already off", async () => {
    await fullScreen.exit();
    expect(setFullscreen).not.toHaveBeenCalled();
  });

  it("keeps the same video element, so nothing loads again", async () => {
    const { container } = render(preview());
    const video = container.querySelector("video");
    fireEvent.click(screen.getByRole("button", { name: "Full screen" }));
    await act(async () => {});
    expect(fullScreen.on).toBe(true);
    expect(container.querySelector("video")).toBe(video);
    fireEvent.click(screen.getByRole("button", { name: "Exit full screen" }));
    await act(async () => {});
    expect(fullScreen.on).toBe(false);
    expect(container.querySelector("video")).toBe(video);
  });

  it("has a slider that moves through the video, only in full screen", async () => {
    const seg = { id: "a", label: "A", kind: "waypoint", video: "a.mp4", videoDuration: 90, trimIn: 0, trimOut: 90, audioOffset: 0, volume: 1, muted: false } as any;
    render(preview({ ...emptyTimeline(), segments: [seg] }));
    expect(screen.queryByRole("slider")).toBeNull();
    await act(() => fullScreen.enter());
    const slider = screen.getByRole("slider", { name: "Timeline" }) as HTMLInputElement;
    expect(slider.max).toBe("90");
    fireEvent.change(slider, { target: { value: "75.5" } });
    expect(player.time).toBe(75.5);
    expect(screen.getAllByText(/^1:15/).length).toBeGreaterThan(0);
    act(() => player.set({ time: 30 }));
    expect(slider.value).toBe("30");
  });

  it("keeps the keyboard away from the hidden editor", async () => {
    render(<><button>Hidden</button>{preview()}<div role="menu"><button>Entry</button></div></>);
    const [hidden, entry] = ["Hidden", "Entry"].map((name) => screen.getByText(name));
    hidden.focus();
    await act(() => fullScreen.enter());
    const exit = screen.getByRole("button", { name: "Exit full screen" });
    expect(document.activeElement).toBe(exit);
    act(() => hidden.focus());
    expect(document.activeElement).toBe(exit);
    act(() => screen.getByRole("button", { name: "Play" }).focus());
    expect(document.activeElement).not.toBe(exit);
    act(() => entry.focus());
    expect(document.activeElement).toBe(entry);
    await act(() => fullScreen.exit());
    act(() => hidden.focus());
    expect(document.activeElement).toBe(hidden);
  });

  it("ends when the editor closes", async () => {
    const { unmount } = render(preview());
    await act(() => fullScreen.enter());
    unmount();
    expect(fullScreen.on).toBe(false);
    expect(setFullscreen).toHaveBeenLastCalledWith(false);
  });

  it("hides its buttons after 3 s without movement, and shows them again", async () => {
    vi.useFakeTimers();
    try {
      const { container } = render(preview());
      await act(() => fullScreen.enter());
      const root = container.firstElementChild!;
      expect(root.getAttribute("data-idle")).toBe("false");
      act(() => void vi.advanceTimersByTime(3100));
      expect(root.getAttribute("data-idle")).toBe("true");
      fireEvent.pointerMove(root);
      expect(root.getAttribute("data-idle")).toBe("false");
    } finally {
      vi.useRealTimers();
    }
  });

  it("lets through only the keys that cannot edit", () => {
    for (const key of [" ", "ArrowLeft", "ArrowRight", "m", "f", "Escape"]) expect(keyAllowedInFullScreen(key)).toBe(true);
    for (const key of ["Delete", "Backspace", "s", "S", "ArrowUp", "a"]) expect(keyAllowedInFullScreen(key)).toBe(false);
  });
});
