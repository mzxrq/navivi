import { expect, test, type Page } from "@playwright/test";
import { clip, open } from "./editorPage";

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAoAAAAFCAYAAAB8ZH1oAAAAFUlEQVR42mNkYPhfz0AEYBxVSF+FAP5FDvcfRYWgAAAAAElFTkSuQmCC", "base64");
const timeline = {
  editor: {
    version: 2, customized: true, subtitles: [],
    segments: [clip("a", "Harbor"), clip("b", "Beach")],
    texts: [{ id: "t", segmentId: "a", start: 0, end: 8, title: { text: "Sandan-heki" }, subtitle: { text: "" } }],
    overlays: [{ id: "o", segmentId: "a", start: 0, end: 8, kind: "image", path: "assets/image/cave.png", x: 200, y: 200, width: 400, height: 200 }],
    sounds: [{ id: "m", path: "assets/audio/music/calm.mp3", label: "calm", track: -2, role: "music", start: 0, trimIn: 0, length: 20, duration: 60, volume: 0.5 }],
  },
};
const start = async (page: Page) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/assets/image/*.png", (r) => r.fulfill({ body: PNG, contentType: "image/png" }));
  await open(page, timeline, ["assets/image/cave.png"]);
  page.setDefaultTimeout(5_000);
};
const drag = async (page: Page, from: { x: number; y: number }, dx: number, dy: number) => {
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x + dx / 2, from.y + dy / 2);
  await page.mouse.move(from.x + dx, from.y + dy);
  await page.mouse.up();
};
const middle = async (page: Page, what: string) => {
  const b = (await page.locator(what).boundingBox())!;
  return { x: b.x + b.width / 2, y: b.y + b.height / 2 };
};
const seek = async (page: Page, seconds: number) => {
  const ruler = (await page.getByRole("region", { name: "Timeline" }).locator(".sticky.cursor-pointer").boundingBox())!;
  const first = (await page.locator('[data-clip]').first().boundingBox())!;
  await page.mouse.click(first.x + (first.width / 10) * seconds, ruler.y + ruler.height / 2);
};

test("a banner is moved with two keyframes, on the preview, the panel and the timeline", async ({ page }) => {
  await start(page);
  await expect(page.getByRole("complementary", { name: "Keyframes" })).toHaveCount(0);
  await page.locator('[data-rowkey="video:0"] [data-overlay]').click();
  const panel = page.getByRole("complementary", { name: "Keyframes" });
  await expect(panel).toBeVisible();
  const position = panel.getByRole("group", { name: "Position" });
  await position.getByRole("button", { name: "Add a keyframe" }).click();
  await seek(page, 6);
  await drag(page, await middle(page, "[data-handles]"), 120, 60);
  const marks = page.getByRole("button", { name: /^Keyframe at/ });
  await expect(marks).toHaveCount(2);
  await expect(page.locator("[data-path]")).toBeVisible();
  const x = () => position.getByRole("spinbutton", { name: "Position X" }).inputValue().then(Number);
  const end = await x();
  expect(end).toBeGreaterThan(500);
  await position.getByRole("button", { name: "Previous keyframe" }).click();
  await expect.poll(x).toBe(400);

  // The second one, dragged a second earlier.
  const at = (await marks.nth(1).boundingBox())!;
  const perSecond = (await page.locator("[data-clip]").first().boundingBox())!.width / 10;
  await drag(page, { x: at.x + at.width / 2, y: at.y + at.height / 2 }, -2 * perSecond, 0);
  await expect.poll(async () => (await marks.nth(1).boundingBox())!.x).toBeLessThan(at.x - perSecond);
  await page.keyboard.press("Control+z");
  await expect.poll(async () => Math.abs((await marks.nth(1).boundingBox())!.x - at.x)).toBeLessThan(2);

  await panel.getByRole("button", { name: "Close" }).click();
  await expect(panel).toHaveCount(0);
  await expect(marks).toHaveCount(0);
});

test("a corner sizes and the round handle turns; a title is picked on the preview", async ({ page }) => {
  await start(page);
  await page.locator('[data-rowkey="video:0"] [data-overlay]').click();
  const panel = page.getByRole("complementary", { name: "Keyframes" });
  const value = (name: string) => panel.getByRole("spinbutton", { name }).inputValue().then(Number);
  const box = (await page.locator("[data-handles]").boundingBox())!;
  await drag(page, { x: box.x + box.width, y: box.y + box.height }, box.width / 2, box.height / 2);
  await expect.poll(() => value("Size")).toBeGreaterThan(180);
  const turn = await middle(page, '[data-handles] button[aria-label="Rotation"]');
  const at = await middle(page, "[data-handles]");
  await drag(page, turn, at.y - turn.y, at.y - turn.y); // a quarter turn, to the right of its middle
  await expect.poll(() => value("Rotation")).toBe(90);

  await seek(page, 3); // it has come in by then
  await page.locator("[data-line]").click();
  await expect(panel.getByText("Sandan-heki")).toBeVisible();
  const handles = (await page.locator("[data-handles]").boundingBox())!;
  const letters = (await page.locator("[data-line]").boundingBox())!;
  for (const side of ["x", "y", "width", "height"] as const) expect(Math.abs(handles[side] - letters[side])).toBeLessThan(3);
});

test("the volume goes down for a while", async ({ page }) => {
  await start(page);
  await page.locator('[data-rowkey="music"] [data-sound]').click({ position: { x: 20, y: 5 } });
  const line = page.locator("[data-volume-line]");
  await expect(line).toHaveCount(1);
  const box = (await line.boundingBox())!;
  const y = box.y + box.height / 2;
  const points = page.getByRole("button", { name: /^Keyframe at/ });
  for (const [i, share] of [0.2, 0.3, 0.6, 0.7].entries()) {
    await page.mouse.dblclick(box.x + box.width * share, y);
    await expect(points).toHaveCount(i + 1);
  }
  await drag(page, { x: box.x + box.width * 0.45, y }, 0, 9);
  const heights = async () => Promise.all((await points.all()).map(async (p) => (await p.boundingBox())!.y));
  const [a, b, c, d] = await heights();
  expect(b).toBeGreaterThan(a + 5);
  expect(Math.abs(b - c)).toBeLessThan(1);
  expect(Math.abs(a - d)).toBeLessThan(1);
});
