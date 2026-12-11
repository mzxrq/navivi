import { describe, expect, it } from "vitest";
import { emptyTimeline, exportOptionsFrom, toManifest } from "../../../src/features/editor/model";
import { addWarning } from "../../../src/utils/pipelineLog";

const logo = { file: "assets/image/mark.png", corner: "top-right" as const, size: 8 };

describe("video logo", () => {
  it("goes into the export options, null when there is none", () => {
    expect(exportOptionsFrom({ logo }).logo).toEqual(logo);
    expect(exportOptionsFrom({}).logo).toBeNull();
  });

  it("is written to timeline.json, null included, so a removed logo stays removed", () => {
    expect(toManifest("p", emptyTimeline(), undefined, { logo }).logo).toEqual(logo);
    expect(toManifest("p", emptyTimeline(), undefined, { logo: null }).logo).toBeNull();
  });

  it("leaves the key out when no options are given, so the project's setting is used", () => {
    expect("logo" in toManifest("p", emptyTimeline())).toBe(false);
  });

  it("keeps a logo warning from the export", () => {
    expect(addWarning([], '{"code":"logo","detail":"mark.png"}')).toEqual([{ code: "logo", detail: "mark.png" }]);
  });
});
