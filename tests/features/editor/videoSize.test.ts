// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { fitTimeline, loadTimelineSize, saveTimelineSize } from "../../../src/features/editor/videoSize";

beforeEach(() => localStorage.clear());

describe("fitTimeline", () => {
  it("keeps today's height while the size is automatic", () => {
    expect(fitTimeline(null, 344, 900)).toBe(344);
  });

  it("makes room for the video in a small window while the size is automatic", () => {
    expect(fitTimeline(null, 344, 450)).toBe(218);
  });

  it("keeps a wanted height that fits", () => {
    expect(fitTimeline(260, 344, 900)).toBe(260);
  });

  it("leaves the video 160 px", () => {
    expect(fitTimeline(700, 344, 500)).toBe(268);
  });

  it("leaves the timeline 140 px, even where both do not fit", () => {
    expect(fitTimeline(20, 344, 900)).toBe(140);
    expect(fitTimeline(300, 344, 200)).toBe(140);
  });
});

describe("the remembered size", () => {
  it("comes back, and null is automatic again", () => {
    expect(loadTimelineSize()).toBeNull();
    saveTimelineSize(260);
    expect(loadTimelineSize()).toBe(260);
    saveTimelineSize(null);
    expect(loadTimelineSize()).toBeNull();
  });

  it("is automatic when the saved value cannot be read", () => {
    localStorage.setItem("navivi_timeline_height", "abc");
    expect(loadTimelineSize()).toBeNull();
  });
});
