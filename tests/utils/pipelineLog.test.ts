import { expect, it } from "vitest";
import { appendPipelineOutput, emptyPipelineLog, lastPipelineError, stageCount } from "../../src/utils/pipelineLog";

const log = (...lines: string[]) => lines.reduce((s, l) => appendPipelineOutput(s, l), emptyPipelineLog());
const after = (...lines: string[]) => stageCount(log(...lines));

it("reads how many things of its stage are done from its newest line, not from the stage's number", () => {
  expect(after()).toEqual({ done: 0, total: 0 });
  expect(after("[00:01] [2/7] Generating narration...")).toEqual({ done: 0, total: 0 });
  expect(after("[00:01] [2/7] Generating narration...", "[00:09] [2/7] Voice 3/5 — ETA ~00:20")).toEqual({ done: 3, total: 5 });
  expect(after("[00:01] [2/7] Generating narration...", "[00:09] [2/7] Voice 3/5", "[00:12] [3/7] Subtitles")).toEqual({ done: 0, total: 0 });
});

it("collects each warning once", () => {
  const line = 'NAVIVI_WARNING {"code": "voice", "detail": "Kada"}\n';
  expect(log(`${line}${line}NAVIVI_WARNING broken\n`).warnings).toEqual([{ code: "voice", detail: "Kada" }]);
  expect(log('NAVIVI_WARNING {"code": "noise", "detail": "note.wav"}').warnings).toHaveLength(1);
});

it("tells the last error: the run's own answer, else what a traceback or an [ERROR] line says", () => {
  const error = (...lines: string[]) => lastPipelineError(log(...lines));
  expect(error("[00:01] [1/7] Parsing", "frame=  94 fps=7.0", "[WARNING] No GPU error")).toBeNull();
  expect(error("12:00 [ERROR] Disk is full", "[00:02] [1/7] Next")).toBe("Disk is full");
  expect(error("Traceback (most recent call last):", '  File "main.py", line 3, in run', "    go()", "ValueError: no stops")).toBe("ValueError: no stops");
  expect(error("[ERROR] Disk is full", "{", '  "success": false,', '  "error": "No voice engine",', '  "error_type": "RuntimeError"', "}")).toBe("RuntimeError: No voice engine");
  expect(error("{", '  "success": true', "}")).toBeNull();
});
