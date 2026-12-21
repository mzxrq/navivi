import { expect, it } from "vitest";
import { exportFileName, withMp4 } from "../../../src/features/editor/exportPath";

it("names the file after the project", () => {
  expect(exportFileName("犬鳴山")).toBe("犬鳴山.mp4");
  expect(exportFileName('a/b: "c"')).toBe("a b c.mp4");
  expect(exportFileName("  ")).toBe("video.mp4");
});

it("adds .mp4 only when missing", () => {
  expect(withMp4("D:\\v\\trip")).toBe("D:\\v\\trip.mp4");
  expect(withMp4("D:\\v\\trip.MP4")).toBe("D:\\v\\trip.MP4");
});
