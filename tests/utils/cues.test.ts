import { describe, expect, it } from "vitest";
import fixture from "../fixtures/cue_tags.json";
import * as c from "../../src/utils/cues";

const tags = (s: string) => c.findCues(s).map((t) => t.tag);

describe("cue tokens", () => {
  it("accepts exactly what the pipeline accepts", () => {
    for (const tag of fixture.cues) expect(tags(`{${tag}}`)).toEqual([tag]);
    for (const tag of fixture.not_cues) expect(tags(`{${tag}}`)).toEqual([]);
    expect(tags("{unknown}{n}{1}")).toEqual(["1"]);
    expect(tags("{1}")).toEqual(["1"]); // a second call starts from the beginning
  });

  it("pairs a closer with the latest opener only", () => {
    const cues = c.findCues("{view}{view wait:灯台}{/view}{/view}");
    expect([0, 1, 2, 3].map((i) => c.partnerOf(cues, i))).toEqual([-1, 2, 1, -1]);
  });

  it("moves a piece, snapping out of another one", () => {
    expect(c.moveCue("{1}あい{go}", 0, 4)).toBe("あ{1}い{go}");
    expect(c.moveCue("{1}あい{go}", 0, 8)).toBe("あい{go}{1}");
    expect(c.moveCue("あい{end}", 0, 0)).toBe("{end}あい");
    expect(c.moveCue("{end}あ\n", 0, 7)).toBe("あ\n{end}");
  });

  it("never lets a pair cross", () => {
    const text = "あ{slow}い{/slow}う{slow}え{/slow}";
    expect(c.moveCue(text, 1, 0)).toBe(text); // closer before its opener
    expect(c.moveCue(text, 0, text.length)).toBe(text); // opener past its closer
    expect(c.moveCue("{slow}い{/slow}う", 1, 15)).toBe("{slow}いう{/slow}");
  });

  it("deletes pairs by kind", () => {
    expect(c.deleteCue("{slow}あ{/slow}", 1)).toBe("あ");
    expect(c.deleteCue("{view}あ{/view}", 0)).toBe("あ");
    expect(c.deleteCue("{view}あ{/view}", 1)).toBe("{view}あ");
  });

  it("deletes one piece at a time from the keyboard", () => {
    expect(c.deleteAt("{1}{go}", 3, "back")).toEqual({ text: "{go}", caret: 0 });
    expect(c.deleteAt("{1}{go}", 3, "forward")).toEqual({ text: "{1}", caret: 3 });
    expect(c.deleteAt("あい", 1, "back")).toBeNull();
  });

  it("keeps the caret outside pieces", () => {
    expect(c.snapCaret("{end}", 1, 0)).toBe(5);
    expect(c.snapCaret("{end}", 4, 5)).toBe(0);
    expect(c.snapCaret("{end}", 1)).toBe(0);
  });

  it("edits values and refuses ones the voice would read", () => {
    expect(c.cueValue("view wait:灯台")).toEqual({ field: "view", value: "灯台", photo: "" });
    expect(c.cueValue("photo:加太#3")).toEqual({ field: "photo", value: "加太", photo: "3" });
    expect(c.cueValue("end")).toBeNull();
    expect(c.setCueValue("view wait", "灯台")).toBe("view wait:灯台");
    expect(c.setCueValue("view wait:灯台", "")).toBe("view wait");
    expect(c.setCueValue("at 3", "50%")).toBe("at 50%");
    expect(c.setCueValue("walk on 6", "2.5")).toBe("walk on 2.5");
    expect(c.setCueValue("photo:加太", "友ヶ島", "2")).toBe("photo:友ヶ島#2");
    for (const [tag, bad] of [["at 3", "1.5"], ["photo:加太", ""], ["1", "x"], ["view", "a{b"]]) expect(c.setCueValue(tag, bad)).toBeNull();
    expect(c.retagCue("{end}", 0, "nonsense")).toBe("{end}");
  });
});
