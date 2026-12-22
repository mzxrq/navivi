import { test, expect } from "@playwright/test";

// jsdom has no Content-Security-Policy; index.html's blocks eval and new Function in the real app.
test("the photo board preview draws under the app's security policy", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.addInitScript(() => {
    (window as any).__TAURI_INTERNALS__ = { invoke: async (cmd: string) => (cmd === "plugin:fs|read_dir" ? [] : null) };
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: /New Project/i }).first()).toBeVisible();
  await page.evaluate(async (path) => (await import(path)).mount(), "/tests/e2e/photoBoardPage.tsx");
  const pictures = page.locator("#board-test img");
  await expect(pictures).toHaveCount(3, { timeout: 15_000 });
  await expect(pictures.first()).toHaveCSS("opacity", "1");
  expect(errors.filter((e) => /Content Security Policy|EvalError/.test(e))).toEqual([]);
});
