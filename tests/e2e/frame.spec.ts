import { expect, test, type Page } from "@playwright/test";

const open = async (page: Page, width: number, height: number) => {
  await page.setViewportSize({ width, height });
  await page.addInitScript(() => {
    (window as any).__TAURI_INTERNALS__ = {
      metadata: { currentWindow: { label: "main" }, currentWebview: { label: "main" } },
      transformCallback: () => 1,
      invoke: async (cmd: string) => (cmd === "plugin:fs|read_dir" ? [] : null),
    };
  });
  await page.goto("/");
  await page.getByRole("button", { name: /New Project/i }).first().click();
  await page.locator("button").filter({ hasText: /Create project/i }).click();
  await expect(page.getByRole("tab", { name: "Map" })).toBeVisible();
  await page.waitForTimeout(500); // the screen zooms in for 0.3 s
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

    await page.keyboard.press("p"); // Add stop
    await page.mouse.click(map.x + map.width / 2, map.y + map.height / 2);
    await expect(page.locator("aside")).toContainText("1 stops");
  });
}
