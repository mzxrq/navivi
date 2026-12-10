import { describe, expect, it } from "vitest";
import { movePoint, outline, presetOf, presetShape, regularPolygon, slanted, validShape } from "../../../src/features/page/shapes";
import { bannersFromHud, hudWithBanners, pageFromTemplate, templateText } from "../../../src/features/page/pageModel";

describe("shapes", () => {
  it("outlines like the video does", () => {
    const p = outline({ ...(presetShape("rounded") as object), round: 0.2 } as never, 100, 100);
    expect(p).toHaveLength(36);
    expect(p[4][0]).toBeCloseTo(5);
    expect(p[4][1]).toBeCloseTo(5);
    expect(outline({ kind: "ellipse" }, 200, 100)[16][0]).toBeCloseTo(200);
  });
  it("knows which preset a shape is", () => {
    for (const p of ["rect", "rounded", "ellipse", "polygon", "slant"] as const) expect(presetOf(presetShape(p))).toBe(p);
    expect(presetOf(slanted(-0.3))).toBe("slant");
    expect(regularPolygon(4)).toEqual({ kind: "polygon", points: [[0.5, 0], [1, 0.5], [0.5, 1], [0, 0.5]] });
  });
  it("keeps a dragged corner inside the box", () => {
    expect(movePoint(regularPolygon(4), 0, 1.4, -2)).toMatchObject({ points: [[1, 0], [1, 0.5], [0.5, 1], [0, 0.5]] });
  });
  it("survives hud.json and a template; a bad one is dropped on import", () => {
    const shape = { kind: "ellipse" } as const;
    const [b] = bannersFromHud({ layout: { custom1: { shape, items: [] } } });
    expect(bannersFromHud(hudWithBanners({}, [b]))[0].shape).toEqual(shape);
    const section = { id: "pic", kind: "pic" as const, x: 0, y: 0, w: 1, h: 1, z: 0, shape: { kind: "star" } as never };
    const read = pageFromTemplate(templateText({ sections: { leg: [section], stop: [] }, banners: [{ ...b, shape: { kind: "star" } as never }], compass: null }));
    if (typeof read === "string") throw new Error(read);
    expect(read.sections.leg[0].shape).toBeUndefined();
    expect(read.banners[0].shape).toBeUndefined();
    const square = [[0, 0], [1, 0], [1, 1], [0, 1]];
    for (const bad of ["circle", { kind: "star" }, { kind: "polygon", points: [[0, 0], [1, 1]] }, { kind: "polygon", points: Array(9).fill([0, 0]) },
      { kind: "polygon", points: [[0, 0], [1, 0], [2, 1]] }, { kind: "polygon", points: square, round: 0.6 }, { kind: "polygon", points: square, round: true },
      { kind: "polygon", points: square, round: -0.1 }, { kind: "polygon", points: [[0, 0, 0], [1, 0], [1, 1]] }, { kind: "polygon", points: [[0, 0], [1, 0], [true, 1]] }])
      expect(validShape(bad)).toBe(false);
  });
});
