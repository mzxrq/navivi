import { readFileSync, readdirSync } from "node:fs";
import { expect, it } from "vitest";

const files = readdirSync("src", { recursive: true, encoding: "utf8" }).filter((f) => f.endsWith(".tsx"));
const using = (words: RegExp) => files.filter((f) => words.test(readFileSync(`src/${f}`, "utf8"))).map((f) => f.replace(/\\/g, "/"));

it("nothing is placed by the old 40 px title bar", () => {
  expect(using(/\b(top-10|pt-10)\b/)).toEqual([]);
});
