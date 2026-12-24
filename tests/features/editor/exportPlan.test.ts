import { expect, it } from "vitest";
import { exportSteps, fullSteps } from "../../../src/features/editor/exportPlan";

const job = (id: string, seconds: number) => ({ id, kind: id.split(":")[0], state: "missing" as const, key: "k", seconds });
const reply = { recordSeconds: { "1": 50, "2": 60, "3": 70 }, exportRates: { "720p": 0.3, "1080p": 0.7, "1440p": 1.2, "4k": 2.8 } };

it("a project made in one go has the pipeline's stages, then the file", () => {
  const stages = { gps: 1, tts: 2, subtitles: 3, upscale: 4, attraction: 5, route: 6, intro: 7, export: 8 };
  expect(fullSteps(stages)).toEqual([
    { id: "gps", seconds: 1 }, { id: "narration", seconds: 2 }, { id: "subtitles", seconds: 3 }, { id: "photos", seconds: 4 },
    { id: "attractions", seconds: 5 }, { id: "route", seconds: 6 }, { id: "finish", seconds: 7 }, { id: "export", seconds: 8 },
  ]);
});

it("the parts to make, the walks to record, then the file", () => {
  expect(exportSteps([job("voice:leg:1", 15), job("clip:0", 28)], [{ leg: 1, recorded: true }, { leg: 2, recorded: false }], reply, "1080p", 100)).toEqual([
    { id: "voice:leg:1", seconds: 15 }, { id: "clip:0", seconds: 28 }, { id: "record:2", seconds: 60 }, { id: "export", seconds: 70 },
  ]);
});

it("a walk that is still to be made is recorded after that, once", () => {
  const ids = (jobs: string[], recorded: boolean) => exportSteps(jobs.map((id) => job(id, 1)), [{ leg: 3, recorded }], reply, "1080p", 1).map((s) => s.id);
  expect(ids(["walk:3"], true)).toEqual(["walk:3", "record:3", "export"]);
  expect(ids(["walk:3"], false)).toEqual(["walk:3", "record:3", "export"]);
  expect(ids(["record:3"], false)).toEqual(["record:3", "export"]);
});

it("with nothing to make only the file is left, and a larger one takes longer", () => {
  const seconds = (size: string) => exportSteps([], [], reply, size, 100).map((s) => s.seconds);
  expect(seconds("1080p")).toEqual([70]);
  expect(seconds("4k")).toEqual([280]);
});
