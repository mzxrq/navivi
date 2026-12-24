import { expect, it } from "vitest";
import { appendPipelineOutput, emptyPipelineLog, stageCount } from "../../src/utils/pipelineLog";

const after = (...lines: string[]) => stageCount(lines.reduce((s, l) => appendPipelineOutput(s, l), emptyPipelineLog()));

it("reads how many things of its stage are done from its newest line, not from the stage's number", () => {
  expect(after()).toEqual({ done: 0, total: 0 });
  expect(after("[00:01] [2/7] Generating narration...")).toEqual({ done: 0, total: 0 });
  expect(after("[00:01] [2/7] Generating narration...", "[00:09] [2/7] Voice 3/5 — ETA ~00:20")).toEqual({ done: 3, total: 5 });
  expect(after("[00:01] [2/7] Generating narration...", "[00:09] [2/7] Voice 3/5", "[00:12] [3/7] Subtitles")).toEqual({ done: 0, total: 0 });
});
