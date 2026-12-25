import { expect, test, type Page } from "@playwright/test";

const clip = (id: string, name: string, over = {}) => ({ id, label: name, kind: "custom", video: `assets/video/user/${name}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0, ...over });
// Saved before audio was its own object: the first clip has a voice with a subtitle.
const saved = {
  editor: {
    version: 1, customized: true, texts: [], music: null,
    segments: [clip("a", "Harbor", { audio: "assets/audio/harbor.wav", audioDuration: 6, audioOffset: 1 }), clip("b", "Beach")],
    subtitles: [{ id: "s", segmentId: "a", start: 1, end: 3, text: "The old harbor" }],
  },
};

const open = async (page: Page) => {
  await page.addInitScript((timeline) => {
    const dir = "/docs/Navivi/Workspaces/walk";
    const project = { id: "walk", name: "Walk", directoryPath: dir, updatedAt: 1, createdAt: 1, lastOpenedAt: 1, path: dir, status: "saved" };
    const files = new Map<string, string>([
      [`${dir}/job_config.json`, JSON.stringify({ project_id: "walk", project_name: "Walk", waypoints: [], settings: {} })],
      [`${dir}/timeline.json`, JSON.stringify(timeline)],
    ]);
    const versions: any[] = ((window as any).__versions = []);
    (window as any).__files = files;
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
        if (cmd === "version_list") return versions;
        if (cmd === "version_create") return versions.unshift(a.version), a.version;
        if (cmd === "project_list") return [project];
        if (cmd.startsWith("project_")) return project;
        if (cmd === "route_cache_get_all" || cmd === "settings_get") return {};
        if (cmd === "settings_put") return a.settings;
        if (cmd === "tidy_project_folder") return { moved: [], removed: [], kept: [] };
        if (cmd.startsWith("run_python")) return JSON.stringify({ success: true, parts: [], jobs: [], walks: [] });
        return null;
      },
    };
  }, saved);
  await page.goto("/");
  await page.getByText("Walk", { exact: true }).first().dblclick();
  await page.getByRole("tab", { name: "Video" }).click();
};

test("an old project opens with its voices, and a clip can go without them", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page);
  page.setDefaultTimeout(5_000);
  const voices = page.locator('[data-rowkey="voice"] [data-sound]');
  const undo = page.getByRole("button", { name: "Undo" });
  await expect(voices).toHaveCount(1);
  const start = async () => (await voices.first().boundingBox())!.x;
  const before = await start();

  // Moving it leaves the clips where they are.
  const at = (await voices.first().boundingBox())!;
  await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
  await page.mouse.down();
  await page.mouse.move(at.x + at.width / 2 + 60, at.y + at.height / 2, { steps: 5 });
  await page.mouse.up();
  expect(await start()).toBeGreaterThan(before + 40);
  await expect(page.getByText("Linked to clip").first()).toBeVisible(); // the voice is selected, not its clip
  const moved = await start();

  await page.locator(`[data-rowkey="clips"] .cursor-grab`).first().click({ position: { x: 100, y: 30 } });
  await expect(page.getByRole("button", { name: "Reset trim" })).toBeVisible();
  await page.keyboard.press("Delete");
  await expect(page.getByRole("dialog")).toContainText("Delete the audio too?");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.keyboard.press("Delete");
  await page.getByRole("button", { name: "Delete the clip only" }).click();
  await expect(voices).toHaveCount(1);
  expect(await start()).toBeCloseTo(moved, 0);
  await expect(page.getByText("The old harbor").first()).toBeVisible();

  await undo.click();
  await expect(voices.first()).toHaveAttribute("title", "Drag to shift the narration"); // linked again
  expect(await start()).toBeCloseTo(moved, 0);

  // The first save keeps the project as it was; the next one adds nothing.
  const file = () => page.evaluate(() => JSON.parse((window as any).__files.get("/docs/Navivi/Workspaces/walk/timeline.json")));
  await page.keyboard.press("Control+s");
  await expect.poll(async () => (await file()).editor.version).toBe(2);
  expect((await file()).sounds).toMatchObject([{ path: "assets/audio/harbor.wav", role: "voice" }]);
  await voices.first().click();
  await page.keyboard.press("m");
  await page.keyboard.press("Control+s");
  await expect.poll(async () => (await file()).sounds).toBeUndefined(); // muted
  const kept = await page.evaluate(() => (window as any).__versions.map((v: any) => [v.label, v.snapshot.timeline.segments[0].audio]));
  expect(kept.filter(([label]: string[]) => label !== "Saved version")).toEqual([["Before the audio update", "assets/audio/harbor.wav"]]);
});
