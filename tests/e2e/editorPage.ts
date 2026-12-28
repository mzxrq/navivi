import type { Page } from "@playwright/test";

export const clip = (id: string, name: string, over = {}) => ({ id, label: name, kind: "custom", video: `assets/video/user/${name}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0, ...over });

/** Opens a project with this timeline (and these files in it) in the video editor, in a browser without the desktop app. */
export const open = async (page: Page, timeline: unknown, more: string[] = []) => {
  await page.addInitScript(([timeline, more]) => {
    const dir = "/docs/Navivi/Workspaces/walk";
    const project = { id: "walk", name: "Walk", directoryPath: dir, updatedAt: 1, createdAt: 1, lastOpenedAt: 1, path: dir, status: "saved" };
    const files = new Map<string, string>([
      [`${dir}/job_config.json`, JSON.stringify({ project_id: "walk", project_name: "Walk", waypoints: [], settings: {} })],
      [`${dir}/timeline.json`, JSON.stringify(timeline)],
      ["/docs/Navivi/Music/Sea.wav", ""],
      ...more.map((f): [string, string] => [`${dir}/${f}`, ""]),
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
        if (cmd === "plugin:fs|exists") return a.path === dir || files.has(a.path) || [...files.keys()].some((f) => f.startsWith(`${a.path}/`));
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
  }, [timeline as { editor: object }, more] as const);
  await page.goto("/");
  await page.getByText("Walk", { exact: true }).first().dblclick();
  await page.getByRole("tab", { name: /^(Video|動画)$/ }).click();
  // The editor zooms in as it opens: a position read before that ends is a few pixels off.
  await page.locator(".animate-in").evaluateAll((all) => Promise.allSettled(all.flatMap((x) => x.getAnimations()).map((x) => x.finished)));
};
