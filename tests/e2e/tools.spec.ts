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
