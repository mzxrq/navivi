import { describe, expect, it } from "vitest";
import { appendPipelineOutput, emptyPipelineLog } from "../../src/utils/pipelineLog";

describe("NAVIVI_WARNING lines", () => {
  it("are collected once each and stay out of the log", () => {
    const line = 'NAVIVI_WARNING {"code": "voice", "detail": "Kada"}\n';
    const log = appendPipelineOutput(emptyPipelineLog(), `${line}${line}NAVIVI_WARNING broken\n`);
    expect(log.warnings).toEqual([{ code: "voice", detail: "Kada" }]);
    expect(log.lines).toEqual([]);
  });
});
