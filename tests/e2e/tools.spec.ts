import { expect, test, type Page } from "@playwright/test";
import { clip, open } from "./editorPage";

const three = { editor: { version: 2, customized: true, texts: [], subtitles: [], sounds: [], segments: [clip("a", "Harbor"), clip("b", "Beach"), clip("c", "Temple")] } };
const clips = (page: Page) => page.locator(`[data-rowkey="clips"] .cursor-grab`);

test("a transition is picked on the button between two clips", async ({ page }) => {
  await open(page, three);
  const join = page.getByRole("button", { name: "Transition: Between Harbor and Beach" });
  await join.click();
  const menu = page.getByRole("menu");
  await menu.getByRole("button", { name: "Wipe" }).click();
  await expect(menu.getByRole("button", { name: "Wipe" })).toHaveAttribute("aria-pressed", "true");
  await expect(menu.getByText("0.5 s")).toBeVisible();
  await menu.getByRole("slider", { name: "Length" }).press("ArrowRight");
  await expect(menu.getByText("0.6 s")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await clips(page).first().click({ button: "right", position: { x: 100, y: 45 } });
  await page.getByRole("menuitem", { name: "Transition" }).click();
  await expect(page.getByRole("menu").last().getByRole("button", { name: "Wipe" })).toHaveAttribute("aria-pressed", "true");
});

const names = (page: Page) => clips(page).evaluateAll((all) => all.map((x) => x.textContent!.match(/Harbor|Beach|Temple/)?.[0]));

test("a clip and a title are cut, copied and pasted with the keys and the menu", async ({ page }) => {
  await open(page, { editor: { ...three.editor, texts: [{ id: "t", segmentId: "a", start: 1, end: 3, title: { text: "Hello" }, subtitle: { text: "" } }] } });
  const pick = (i: number, button: "left" | "right" = "left") => clips(page).nth(i).click({ button, position: { x: 100, y: 45 } });
  await pick(0, "right");
  await expect(page.getByRole("menuitem", { name: "Paste" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu")).toBeHidden();
  await page.keyboard.press("Control+c");
  await page.keyboard.press("Control+v");
  await expect.poll(() => names(page)).toEqual(["Harbor", "Harbor", "Beach", "Temple"]);
  await expect(page.getByText("Hello", { exact: true })).toHaveCount(2);
  await page.keyboard.press("Control+x");
  await expect.poll(() => names(page)).toEqual(["Harbor", "Beach", "Temple"]);
  await pick(2, "right");
  await page.getByRole("menuitem", { name: "Paste" }).click();
  await expect.poll(() => names(page)).toEqual(["Harbor", "Harbor", "Beach", "Temple"]);
  // In a text field the keys are the field's.
  await page.getByRole("textbox").first().click();
  await page.keyboard.press("Control+v");
  await expect(clips(page)).toHaveCount(4);
  await page.locator(`[data-rowkey="text:0"]`).getByText("Hello").first().click();
  await page.keyboard.press("Control+d");
  await expect(page.locator(`[data-rowkey="text:0"]`).getByText("Hello")).toHaveCount(3);
});

test("the razor cuts where it is clicked, and the menu sets the speed", async ({ page }) => {
  await open(page, three);
  const razor = page.getByRole("button", { name: "Razor" });
  const cutAt = (i: number, x: number) => clips(page).nth(i).click({ position: { x, y: 45 } });
  await cutAt(0, 100); // only selects it
  await expect(clips(page)).toHaveCount(3);
  await page.getByRole("textbox").first().click();
  await page.keyboard.press("b");
  await expect(razor).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("tab", { name: "Video", exact: true }).focus();
  await page.keyboard.press("b");
  await expect(razor).toHaveAttribute("aria-pressed", "true");
  await cutAt(1, 100);
  await expect(clips(page)).toHaveCount(4);
  await cutAt(1, 40);
  await expect(clips(page)).toHaveCount(5);
  await page.keyboard.press("Control+z");
  await expect(clips(page)).toHaveCount(4);
  await page.keyboard.press("Escape");
  await expect(razor).toHaveAttribute("aria-pressed", "false");
  await cutAt(0, 100);
  await expect(clips(page)).toHaveCount(4);

  await clips(page).nth(3).click({ button: "right", position: { x: 100, y: 45 } });
  await page.getByRole("menuitem", { name: "Speed" }).click();
  const speeds = page.getByRole("menu").last();
  await expect(speeds.getByText("This does not affect audio narration.")).toBeVisible();
  await expect(speeds.getByRole("menuitemcheckbox", { name: "Normal" })).toBeChecked();
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/speed.png` });
  await speeds.getByRole("menuitemcheckbox", { name: "2×" }).click();
  await expect(clips(page).nth(3)).toContainText("5.0s · 2×");
  await clips(page).nth(3).click({ button: "right", position: { x: 60, y: 45 } });
  await page.getByRole("menuitem", { name: "Speed" }).click();
  await page.getByRole("menuitem", { name: "Set speed…" }).click();
  await expect(page.locator("#clip-speed")).toBeFocused();
  await page.keyboard.type("0.8");
  await page.keyboard.press("Tab");
  await expect(clips(page).nth(3)).toContainText("0.8×");
  for (let i = 0; i < 3; i++) await page.keyboard.press("Control+z");
  await expect(clips(page)).toHaveCount(3);
});

test("Magic cut shortens the pauses of the video in one step", async ({ page }) => {
  const sentences = [{ text: "One.", start: 0, end: 2 }, { text: "Two.", start: 3.3, end: 5 }];
  const voice = { id: "v", path: "assets/audio/harbor.wav", label: "harbor", track: -1, role: "voice", link: { clip: "a", at: 1 }, trimIn: 0, length: 5, duration: 5, volume: 1, sentences };
  await open(page, { editor: { ...three.editor, sounds: [voice] } });
  const second = async () => Math.round((await page.locator("[data-sound]").nth(1).boundingBox())!.x); // one block per sentence
  const before = await second();
  await page.getByRole("button", { name: "Magic cut" }).click();
  const box = page.getByRole("dialog");
  await expect(box.getByText("1 pause, 1.0 s shorter")).toBeVisible();
  await box.getByRole("button", { name: "Magic cut" }).click();
  await expect(box).toBeHidden();
  await expect.poll(second).toBeLessThan(before - 20);
  await page.keyboard.press("Control+z");
  // The timeline may still settle by a pixel after `before` was read; the cut moves it 34.
  await expect.poll(async () => Math.abs((await second()) - before)).toBeLessThanOrEqual(2);
});

test("the sounds of a clip are set in its menu, which stays open, and in the panel", async ({ page }) => {
  const voice = { id: "v", path: "assets/audio/harbor.wav", label: "harbor", track: -1, role: "voice", link: { clip: "a", at: 1 }, trimIn: 0, length: 6, duration: 6, volume: 1 };
  const own = { ...voice, id: "o", path: "assets/video/user/Harbor.mp4", label: "Harbor", track: 0, role: "clip", follows: true, link: { clip: "a", at: 0 }, length: 10, duration: 10 };
  await open(page, { editor: { ...three.editor, sounds: [voice, own] } });
  await clips(page).first().click({ button: "right", position: { x: 100, y: 45 } });
  await page.getByRole("menuitem", { name: "Audio" }).click();
  const menu = page.getByRole("menu").last();
  await expect(menu.getByText("Narration")).toBeVisible();
  await expect(menu.getByText("Original sound")).toBeVisible();
  await menu.getByRole("slider", { name: "Fade in" }).first().press("ArrowRight");
  await expect(menu.getByText("0.1 s")).toHaveCount(1);
  const [box, value] = [(await menu.boundingBox())!, (await menu.getByText("100%").first().boundingBox())!];
  expect(value.x + value.width).toBeLessThan(box.x + box.width);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu")).toHaveCount(0);
  await page.locator(`[data-sound="v"]`).click();
  await expect(page.getByText("0.1 s")).toBeVisible();
  await expect(page.getByRole("switch", { name: "Noise reduction" })).toHaveCount(0);
  await page.locator(`[data-sound="o"]`).click();
  await page.getByRole("switch", { name: "Noise reduction" }).click();
  await expect(page.getByRole("switch", { name: "Noise reduction" })).toHaveAttribute("aria-checked", "true");
});

test("the Add panel marks what is in the video, and its arrow keys leave the playhead alone", async ({ page }) => {
  await open(page, three, ["assets/image/Cliff.jpg", "assets/video/user/Harbor.mp4", "assets/video/user/Sea.mp4"]);
  const add = page.getByRole("tablist", { name: "Add" });
  await add.getByRole("tab", { name: "Photos" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(add.getByRole("tab", { name: "Videos" })).toBeFocused();
  await expect(page.getByText(/^0:00\.0 \//)).toBeVisible();
  const used = page.getByRole("region", { name: "In the video" });
  await expect(used.getByText("Harbor")).toBeVisible();
  await expect(page.getByRole("region", { name: "Not used yet" }).getByText("Sea")).toBeVisible();
  await clips(page).first().click();
  await page.keyboard.press("Delete");
  await expect(used).toBeHidden();
  await page.getByRole("tab", { name: "Text" }).click();
  await page.getByRole("button", { name: "Title", exact: true }).click();
  await expect(page.locator(`[data-rowkey="text:0"]`).getByText("Title", { exact: true }).first()).toBeVisible();
});

test("a group of settings that opens stays in view in a small window", async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 600 });
  await open(page, { editor: { ...three.editor, texts: [{ id: "t", segmentId: "a", start: 0, end: 5, title: { text: "Seaside" }, subtitle: { text: "" } }] } });
  await page.locator(`[data-rowkey="text:0"]`).getByText("Seaside").first().click();
  await expect(page.getByRole("textbox", { name: "Title", exact: true })).toBeInViewport({ ratio: 0.9 }); // selecting it scrolls nothing
  for (const name of ["Animation", "Look", "Timing", "Animation"]) {
    const head = page.getByRole("button", { name: new RegExp(`^${name}`), expanded: false });
    await head.click();
    await expect(page.getByRole("button", { name, exact: true, expanded: true })).toBeInViewport({ ratio: 0.9 });
  }
  await expect(page.getByText("Appears after")).toBeInViewport({ ratio: 0.9 });
});

test("words typed in a title are kept when something in the timeline is clicked or dragged", async ({ page }) => {
  const text = (id: string, segmentId: string, words: string) => ({ id, segmentId, start: 1, end: 4, title: { text: words }, subtitle: { text: "" } });
  await open(page, { editor: { ...three.editor, texts: [text("t", "a", "Seaside"), text("u", "b", "Cave")] } });
  const lane = page.locator(`[data-rowkey="text:0"]`);
  const box = page.getByRole("textbox", { name: "Title", exact: true });
  await lane.getByText("Seaside").first().click();
  await box.fill("Harbor walk");
  await lane.getByText("Cave").first().click(); // another title
  await expect(box).toHaveValue("Cave");
  await expect(lane.getByText("Harbor walk").first()).toBeVisible();
  await box.fill("Blue cave");
  await clips(page).first().click(); // a clip
  await expect(lane.getByText("Blue cave").first()).toBeVisible();
  await lane.getByText("Blue cave").first().click();
  await box.fill("Old cave");
  const at = (await lane.getByText("Harbor walk").first().boundingBox())!;
  await page.mouse.move(at.x + 5, at.y + 5);
  await page.mouse.down();
  await page.mouse.move(at.x + 45, at.y + 5, { steps: 4 }); // dragging the other title
  await page.mouse.up();
  await expect(lane.getByText("Old cave").first()).toBeVisible();
  expect((await lane.getByText("Harbor walk").first().boundingBox())!.x).toBeGreaterThan(at.x + 20);
});

test("Space presses the heading that the keyboard is on, and plays after a click with the mouse", async ({ page }) => {
  await open(page, { editor: { ...three.editor, texts: [{ id: "t", segmentId: "a", start: 0, end: 5, title: { text: "Seaside" }, subtitle: { text: "" } }] } });
  await page.locator(`[data-rowkey="text:0"]`).getByText("Seaside").first().click();
  const head = (name: string, expanded: boolean) => page.getByRole("button", { name: new RegExp(`^${name}`), expanded });
  await head("Look", true).focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Space");
  await expect(head("Look", false)).toBeVisible();
  await expect(page.getByRole("button", { name: "Play", exact: true })).toBeVisible();
  await head("Timing", false).click();
  await page.keyboard.press("Space");
  await expect(head("Timing", true)).toBeVisible();
  await expect(page.getByRole("button", { name: "Pause", exact: true })).toBeVisible();
});
