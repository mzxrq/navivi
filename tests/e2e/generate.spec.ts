import { expect, test, type Page } from "@playwright/test";

/** A saved project with one stop, on the map; making a part never ends. */
const open = async (page: Page) => {
  await page.addInitScript(() => {
    const dir = "/docs/Navivi/Workspaces/walk";
    const project = { id: "walk", name: "Walk", directoryPath: dir, updatedAt: 1, createdAt: 1, lastOpenedAt: 1, path: dir, status: "saved" };
    const stop = { id: "a", label: "Harbor", lat: 33.68, lng: 135.34, images: [], attractionNarration: "The old harbor." };
    const files = new Map([[`${dir}/job_config.json`, JSON.stringify({ project_id: "walk", project_name: "Walk", waypoints: [stop], settings: {} })]]);
    const made: string[] = ((window as any).__made = []);
    const jobs = ["voice:stop:0", "clip:0", "outro"].map((id) => ({ id, kind: id.split(":")[0], state: "missing", key: "k", seconds: 5 }));
    let n = 1;
    (window as any).__TAURI_INTERNALS__ = {
      metadata: { currentWindow: { label: "main" }, currentWebview: { label: "main" } },
      transformCallback: () => n++,
      convertFileSrc: (p: string) => p,
      invoke: async (cmd: string, a: any, o: any) => {
        if (/^plugin:path\|(document_dir|resolve_directory|home_dir)/.test(cmd)) return "/docs";
        if (cmd === "plugin:path|join") return a.paths.join("/").replace(/\/+/g, "/");
        if (cmd === "plugin:path|dirname") return a.path.replace(/\/[^/]*$/, "");
        if (cmd === "plugin:path|basename") return a.path.split("/").pop();
        if (cmd === "plugin:fs|exists") return a.path === dir || files.has(a.path);
        if (cmd === "plugin:fs|read_dir") return [...files.keys()].filter((f) => f.replace(/\/[^/]*$/, "") === a.path).map((f) => ({ name: f.split("/").pop(), isFile: true, isDirectory: false, isSymlink: false }));
        if (cmd === "plugin:fs|read_text_file") return [...new TextEncoder().encode(files.get(a.path) ?? "")];
        if (cmd === "plugin:fs|write_text_file") return void files.set(decodeURIComponent(o?.headers?.path ?? ""), new TextDecoder().decode(a));
        if (cmd === "plugin:fs|rename") return files.set(a.newPath, files.get(a.oldPath)!), void files.delete(a.oldPath);
        if (cmd === "project_list") return [project];
        if (cmd.startsWith("project_")) return project;
        if (cmd === "version_list") return [];
        if (cmd === "settings_get" || cmd === "route_cache_get_all") return {};
        if (cmd === "settings_put") return a.settings;
        if (cmd === "tidy_project_folder") return { moved: [], removed: [], kept: [] };
        if (cmd === "run_python_background") return made.push(a.payload), new Promise(() => undefined);
        if (cmd.startsWith("run_python")) return JSON.stringify({ success: true, at: 1, two_at_once: true, parts: [], jobs, walks: [] });
        return null;
      },
    };
  });
  await page.goto("/");
  await page.getByText("Walk", { exact: true }).first().dblclick();
  await expect(page.getByRole("tab").first()).toBeVisible();
};

for (const [width, height] of [[1440, 900], [1000, 600]]) {
  test(`Generate assets starts from the map and can be paused, ${width} x ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await open(page);
    await page.getByRole("button", { name: "Generate assets" }).click();
    await expect.poll(() => page.evaluate(() => (window as any).__made)).toEqual(["make voice:stop:0", "make outro"]);
    await expect(page.getByRole("tab", { name: "Map" })).toHaveAttribute("aria-selected", "true");
    const button = page.locator("header").getByRole("button", { name: "Pause" });
    await expect(button).toHaveText(/^[1-9]\d?%/);
    const [at, last] = [(await button.boundingBox())!, (await page.getByRole("button", { name: "Export video" }).boundingBox())!];
    expect(at.x + at.width).toBeLessThanOrEqual(last.x);
    expect(last.x + last.width).toBeLessThanOrEqual(width - 15);
    await button.click();
    // The part being made is finished first; the button already offers to go on.
    await expect(page.locator("header").getByRole("button", { name: "Resume" })).toHaveText(/^[1-9]\d?%/);
    await expect(page.locator("footer").getByRole("button", { name: "Resume" })).toBeVisible();
  });
}
