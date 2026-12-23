import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { CAPTION } from "../../src/utils/subtitleLook";
import { DEFAULT_WALK_COLOR } from "../../src/utils/walkColor";
import { ASCENT_M_PER_HOUR, MODE_ALIAS, SPEED_KMH } from "../../src/utils/legEstimate";

// legEstimate.ts is a copy of these tuning.py numbers: the sidebar and the narration must quote the same minutes.
const tuning = readFileSync("src-tauri/src-python/services/tuning.py", "utf-8");

describe("legEstimate mirrors tuning.py", () => {
  it("speeds per mode", () => {
    const block = /REPORTED_MODE_SPEED_KMH: Dict\[str, float\] = \{([^}]*)\}/.exec(tuning)![1];
    const py = Object.fromEntries([...block.matchAll(/"(\w+)": ([\d.]+)/g)].map((m) => [m[1], Number(m[2])]));
    expect(SPEED_KMH).toEqual(py);
  });
  it("mode aliases", () => {
    const block = /MODE_ALIASES: Dict\[str, str\] = \{([^}]*)\}/.exec(tuning)![1];
    const py = Object.fromEntries([...block.matchAll(/"(\w+)": "(\w+)"/g)].map((m) => [m[1], m[2]]));
    expect(MODE_ALIAS).toEqual(py);
  });
  it("climb per hour", () => {
    expect(ASCENT_M_PER_HOUR).toBe(Number(/WALKING_ASCENT_M_PER_HOUR = ([\d.]+)/.exec(tuning)![1]));
  });
  it("walk color", () => {
    expect(DEFAULT_WALK_COLOR.join(", ")).toBe(/DEFAULT_WALK_COLOR = \(([^)]+)\)/.exec(tuning)![1]);
  });
  it("caption box", () => {
    const n = (k: string) => Number(new RegExp(`CAPTION_${k} = ([\\d.]+)`).exec(tuning)![1]);
    expect({ d: CAPTION.defaultSize, w: CAPTION.maxWidth, m: CAPTION.marginV, p: CAPTION.padding }).toEqual({
      d: n("DEFAULT_SIZE"), w: n("MAX_WIDTH"), m: n("MARGIN_V"), p: n("BOX_PADDING"),
    });
    expect(CAPTION.boxColor).toBe(/CAPTION_BOX_COLOR = "([^"]+)"/.exec(tuning)![1]);
  });
});
