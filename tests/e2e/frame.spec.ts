import { expect, test, type Page } from "@playwright/test";

const open = async (page: Page, width: number, height: number, name?: string, ai = false) => {
  await page.setViewportSize({ width, height });
  await page.addInitScript((ai) => {
    const models = [...new TextEncoder().encode(JSON.stringify({ models: ai ? [{ name: "schroneko/gemma-2-2b-jpn-it" }] : [] })), 0];
    let read = false;
    (window as any).__TAURI_INTERNALS__ = {
      metadata: { currentWindow: { label: "main" }, currentWebview: { label: "main" } },
      transformCallback: () => 1,
      invoke: async (cmd: string) => {
        if (cmd === "plugin:fs|read_dir") return [];
        if (!ai) return null;
        if (cmd === "plugin:http|fetch") return (read = false), 1;
        if (cmd === "plugin:http|fetch_send") return { status: 200, statusText: "OK", url: "", headers: [], rid: 1 };
        if (cmd === "plugin:http|fetch_read_body") return read ? [1] : ((read = true), models);
        return null;
      },
    };
  }, ai);
  await page.goto("/");
  await page.getByRole("button", { name: /New Project/i }).first().click();
  if (name) await page.locator("#new-project-name").fill(name);
  await page.locator("button").filter({ hasText: /Create project/i }).click();
  await expect(page.getByRole("tab", { name: "Map" })).toBeVisible();
  await expect.poll(async () => Math.abs((await box(page, "aside")).x - 16) < 0.1, { timeout: 10_000 }).toBe(true); // the screen zooms in first
  page.setDefaultTimeout(5_000);
};
const box = async (page: Page, selector: string) => (await page.locator(selector).boundingBox())!;

for (const [width, height] of [[1440, 900], [1000, 600]]) {
  test(`the map screen's panels fit a ${width} x ${height} window`, async ({ page }) => {
    await open(page, width, height);
    const [list, map, bottom] = [await box(page, "aside"), await box(page, "main"), await box(page, "footer")];
    expect(list.x).toBeCloseTo(16, 0);
    expect(map.x - (list.x + list.width)).toBeCloseTo(12, 0);
    expect(width - (map.x + map.width)).toBeCloseTo(16, 0);
    for (const panel of [list, map]) expect(panel.y + panel.height).toBeLessThanOrEqual(bottom.y);
    for (const panel of ["aside", "main"]) await expect(page.locator(panel)).toHaveCSS("border-radius", "20px");

    // Nothing covers the map. No click on it: without a Mapbox key (CI) there is no map to answer.
    const middle = [map.x + map.width / 2, map.y + map.height / 2];
    expect(await page.evaluate(([x, y]) => !!document.elementFromPoint(x, y)?.closest("main"), middle)).toBe(true);
  });
}

for (const [width, height] of [[1440, 900], [1000, 600]]) {
  test(`the video screen's panels fit a ${width} x ${height} window`, async ({ page }) => {
    await open(page, width, height);
    await page.getByRole("tab", { name: "Video", exact: true }).click();
    const timeline = page.getByRole("region", { name: "Timeline" });
    const bar = page.getByRole("separator", { name: "Drag to resize the video" });
    const at = async () => ({ settings: await box(page, "aside"), bar: (await bar.boundingBox())!, timeline: (await timeline.boundingBox())!, bottom: await box(page, "footer") });
    const before = await at();
    expect(width - (before.settings.x + before.settings.width)).toBeCloseTo(16, 0);
    expect(before.settings.y + before.settings.height).toBeLessThanOrEqual(before.bar.y + 0.5);
    expect(before.bar.height).toBeCloseTo(12, 0);
    expect(before.timeline.y).toBeCloseTo(before.bar.y + before.bar.height, 0);
    expect(before.timeline.x).toBeCloseTo(16, 0);
    expect(before.timeline.width).toBeCloseTo(width - 32, 0);
    expect(before.timeline.y + before.timeline.height).toBeLessThanOrEqual(before.bottom.y);
    await expect(timeline.getByRole("button", { name: "Zoom in" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Export video" })).toHaveCount(1);
    expect(before.settings.height).toBeGreaterThanOrEqual(232); // the video's smallest height

    await page.mouse.move(width / 2, before.bar.y + 6);
    await page.mouse.down();
    await page.mouse.move(width / 2, before.bar.y + 46, { steps: 4 });
    await page.mouse.up();
    expect((await at()).timeline.height).toBeCloseTo(before.timeline.height - 40, 0);
  });
}

test("a long project name is cut and no button leaves a small window", async ({ page }) => {
  await open(page, 1000, 600, "A very long name for a walk along the coast of Shirahama in the early summer rain");
  const title = await box(page, "header h1");
  const last = (await page.getByRole("button", { name: "Export video" }).boundingBox())!;
  const minimize = (await page.getByRole("button", { name: "Minimize" }).boundingBox())!;
  expect(title.x + title.width).toBeLessThanOrEqual((await page.getByRole("tablist").boundingBox())!.x);
  expect(last.x + last.width).toBeLessThanOrEqual(minimize.x);
  expect(minimize.x).toBeLessThan(1000);
});

test("the top bar's buttons stay beside the tabs with the assistant on", async ({ page }) => {
  await open(page, 1000, 600, "A very long name for a walk along the coast of Shirahama in the early summer rain", true);
  await expect(page.getByRole("button", { name: "Assistant" })).toBeVisible({ timeout: 10_000 });
  for (const [width, height] of [[1000, 600], [1181, 700], [1181, 900], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    const tabs = (await page.getByRole("tablist").boundingBox())!;
    const undo = (await page.getByRole("button", { name: "Undo" }).boundingBox())!;
    const last = (await page.getByRole("button", { name: "Export video" }).boundingBox())!;
    const title = await box(page, "header h1");
    expect(undo.x, `${width}`).toBeGreaterThanOrEqual(tabs.x + tabs.width);
    expect(title.x + title.width, `${width}`).toBeLessThanOrEqual(tabs.x);
    expect(last.x + last.width, `${width}`).toBeLessThanOrEqual(height > 760 ? width - 15 : (await page.getByRole("button", { name: "Minimize" }).boundingBox())!.x);
  }
});

test("a tip of the top bar is in front of the panels", async ({ page }) => {
  await open(page, 1000, 600);
  const back = page.getByRole("button", { name: "Back to projects" });
  const inFront = await back.locator("span[aria-hidden]").evaluate((tip: HTMLElement) => {
    tip.style.pointerEvents = "auto";
    const r = tip.getBoundingClientRect();
    return tip.contains(document.elementFromPoint(r.x + r.width / 2, r.bottom - 3));
  });
  expect(inFront).toBe(true);
});

test("an open window covers the top bar of a low window too", async ({ page }) => {
  await open(page, 1000, 600);
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  for (const y of [6, 28, 50]) expect(await page.evaluate((y) => !!document.elementFromPoint(460, y)?.closest("header"), y)).toBe(false);
  await expect(page.getByRole("button", { name: "Close", exact: true }).first()).toBeVisible();
});
