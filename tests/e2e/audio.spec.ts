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

const sentence = (text: string, start: number, end: number) => ({ text, start, end });
// Two sentences, the second with a subtitle, and a song.
const spoken = {
  editor: {
    version: 2, customized: true, texts: [],
    segments: [clip("a", "Harbor"), clip("b", "Beach")],
    sounds: [
      { id: "v", path: "assets/audio/harbor.wav", label: "harbor", track: -1, role: "voice", link: { clip: "a", at: 1 }, trimIn: 0, length: 6, duration: 6, volume: 1, sentences: [sentence("The harbor is old.", 0, 2), sentence("Boats still leave.", 3, 5)] },
      { id: "m", path: "assets/audio/music/calm.mp3", label: "calm", track: -2, role: "music", start: 0, toEnd: true, trimIn: 0, length: 20, duration: 60, volume: 0.25 },
    ],
    subtitles: [{ id: "s", voice: "v", start: 3, end: 5, text: "Boats still leave." }],
  },
};

/** 12 silent seconds. */
const wav = () => {
  const b = Buffer.alloc(44 + 12 * 8000, 128);
  b.write("RIFF", 0); b.writeUInt32LE(b.length - 8, 4); b.write("WAVEfmt ", 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(8000, 24); b.writeUInt32LE(8000, 28); b.writeUInt16LE(1, 32); b.writeUInt16LE(8, 34);
  b.write("data", 36); b.writeUInt32LE(b.length - 44, 40);
  return b;
};

const open = async (page: Page, timeline: unknown = saved) => {
  await page.addInitScript((timeline) => {
    const dir = "/docs/Navivi/Workspaces/walk";
    const project = { id: "walk", name: "Walk", directoryPath: dir, updatedAt: 1, createdAt: 1, lastOpenedAt: 1, path: dir, status: "saved" };
    const files = new Map<string, string>([
      [`${dir}/job_config.json`, JSON.stringify({ project_id: "walk", project_name: "Walk", waypoints: [], settings: {} })],
      [`${dir}/timeline.json`, JSON.stringify(timeline)],
      ["/docs/Navivi/Music/Sea.wav", ""],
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
        if (cmd === "copy_asset_file") return `${a.targetDir}/${a.sourcePath.split("/").pop()}`;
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
  }, timeline as typeof saved);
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

test("one sentence is moved and put back, and a second song starts at the playhead", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, spoken);
  page.setDefaultTimeout(5_000);
  const blocks = page.locator('[data-rowkey="voice"] [data-sentence]');
  const songs = page.locator('[data-rowkey="music"] [data-sound]');
  const file = () => page.evaluate(() => JSON.parse((window as any).__files.get("/docs/Navivi/Workspaces/walk/timeline.json")));
  const voices = async () => (await file()).sounds.filter((s: any) => s.role === "voice").map((s: any) => [s.start, s.trimIn]);
  await expect(blocks).toHaveText(["The harbor is old.", "Boats still leave."]);

  // The first click takes the whole voice, the second one sentence; the arrows then move it, not the playhead.
  await blocks.nth(1).click();
  await expect(page.getByRole("button", { name: "Whole voice" })).toHaveAttribute("aria-pressed", "true");
  await blocks.nth(1).click();
  await expect(page.getByRole("button", { name: "Boats still leave." })).toHaveAttribute("aria-pressed", "true");
  for (let i = 0; i < 5; i++) await page.keyboard.press("ArrowRight");
  await expect(page.getByText("0.5 s later")).toBeVisible();
  await page.keyboard.press("Control+s");
  await expect.poll(async () => (await file()).subtitles).toMatchObject([{ start: 4.5, end: 6.5 }]);
  expect(await voices()).toEqual([[1, 0], [4.5, 3]]);

  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(page.getByText("In its place")).toBeVisible();
  await page.keyboard.press("Control+s");
  await expect.poll(voices).toEqual([[1, 0]]);

  // With nothing selected the arrows move the playhead: the new song starts there, and the one playing stops.
  await page.route("**/Sea.wav*", (route) => route.fulfill({ contentType: "audio/wav", body: wav() }));
  await blocks.nth(1).click(); // picked already: nothing is now
  await expect(page.getByRole("button", { name: "Whole voice" })).toHaveCount(0);
  for (let i = 0; i < 2; i++) await page.keyboard.press("Shift+ArrowRight");
  await page.getByRole("button", { name: "Add music" }).click();
  await page.getByText("Sea", { exact: true }).click();
  await page.getByRole("button", { name: "Use this track" }).click();
  await expect(songs).toHaveCount(2);
  await page.keyboard.press("Control+s");
  await expect.poll(async () => (await file()).music).toMatchObject([
    { path: "assets/audio/music/calm.mp3", start: 0, length: 10 },
    { path: "assets/audio/music/Sea.wav", start: 10 },
  ]);

  // Opened again, it is all there.
  await page.getByRole("tab", { name: "Map" }).click();
  const kept = await file();
  const again = await page.context().newPage();
  await open(again, kept);
  await expect(again.locator('[data-rowkey="voice"] [data-sentence]')).toHaveText(["The harbor is old.", "Boats still leave."]);
  await expect(again.locator('[data-rowkey="music"] [data-sound]')).toHaveCount(2);
});

test("the arrow keys leave a sentence alone in full screen, and add no undo step where it cannot go on", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, spoken);
  page.setDefaultTimeout(5_000);
  const blocks = page.locator('[data-rowkey="voice"] [data-sentence]');
  await blocks.nth(1).click();
  await blocks.nth(1).click();
  // One second of room before it.
  for (let i = 0; i < 14; i++) await page.keyboard.press("ArrowLeft");
  await expect(page.getByText("1 s earlier", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("0.9 s earlier", { exact: true })).toBeVisible();

  await page.keyboard.press("f");
  await expect(page.getByRole("button", { name: "Exit full screen" })).toBeVisible();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Exit full screen" })).toHaveCount(0);
  await blocks.nth(1).click();
  await blocks.nth(1).click();
  await expect(page.getByText("0.9 s earlier", { exact: true })).toBeVisible();
});
