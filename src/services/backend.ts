import { invoke } from "@tauri-apps/api/core";
import type {
  DbImportReport, DbLegacyImport, DbProject, DbProjectInput, DbProjectPatch, DbProjectQuery, DbVersion,
  ProjectSettings, ProjectVersion,
} from "../types";
import type { RuntimeStatus } from "./setup";
import type { UpdateInfo } from "./updater";

type RouteCache = Record<string, [number, number][]>;
type SidecarArgs = { action: string; payload: string };

/** Every command the app calls: [arguments, reply]. Rust side: src-tauri/src/commands and db. */
export interface Commands {
  app_ready: [void, void];
  open_in_explorer: [{ path: string | undefined }, void];
  folder_size: [{ path: string }, number];
  copy_asset_file: [{ sourcePath: string; targetDir: string; targetName?: string | null }, string];
  photo_origin: [{ path: string }, [string | null, string | null]];
  convert_gps_to_gpx: [{ inputPath: string; inputFormat: string }, string];
  export_project_archive: [{ sourceDir: string; destFile: string; includeRendered: boolean }, number];
  unzip_project: [{ sourceFile: string; destDir: string }, void];
  duplicate_project_folder: [{ sourceDir: string; destDir: string }, void];
  tidy_project_folder: [
    { projectDir: string; sharedTileCache: string; removeHistory: boolean },
    { moved: string[]; removed: string[]; kept: string[] },
  ];

  run_python_blueprint: [SidecarArgs, string];
  run_python_install: [SidecarArgs, string];
  run_python_utility: [SidecarArgs, string];
  cancel_python_blueprint: [void, string];
  cancel_python_install: [void, string];
  run_python_background: [SidecarArgs, string];
  cancel_python_background: [void, string];
  start_render: [{ configPath: string; force?: boolean }, string];
  cancel_render: [void, string];
  export_video: [{ projectDir: string; outputPath?: string }, string];
  cancel_export: [void, string];
  wake_up_ollama: [void, string];
  runtime_status: [void, RuntimeStatus];
  runtime_install: [void, void];
  runtime_cancel: [void, void];
  install_vc_runtime: [void, void];
  check_for_update: [void, UpdateInfo];
  download_update: [void, void];
  install_update: [void, void];

  project_upsert: [{ input: DbProjectInput }, DbProject];
  project_get: [{ id: string }, DbProject | null];
  project_list: [{ query: DbProjectQuery }, DbProject[]];
  project_update: [{ id: string; patch: DbProjectPatch }, DbProject];
  project_touch_opened: [{ id: string }, DbProject];
  project_forget_opened: [{ id: string }, boolean];
  project_import_legacy: [{ data: DbLegacyImport }, DbImportReport];
  settings_get: [{ projectId: string }, ProjectSettings | null];
  settings_put: [{ projectId: string; settings: ProjectSettings }, ProjectSettings];
  settings_patch: [{ projectId: string; patch: Partial<Record<keyof ProjectSettings, unknown>> }, ProjectSettings];
  version_create: [{ version: DbVersion }, ProjectVersion];
  version_list: [{ projectId: string }, ProjectVersion[]];
  version_get: [{ projectId: string; id: string }, DbVersion | null];
  version_rename: [{ projectId: string; id: string; label: string }, ProjectVersion];
  version_delete: [{ projectId: string; id: string }, boolean];
  route_cache_get_all: [{ projectId: string }, RouteCache];
  route_cache_replace: [{ projectId: string; entries: RouteCache }, number];
  app_setting_get: [{ key: string }, unknown];
  app_setting_set: [{ key: string; value: unknown }, void];

  secret_get: [{ name: string }, string | null];
  secret_set: [{ name: string; value: string }, void];
  secret_delete: [{ name: string }, void];
  oauth_listen_start: [{ nonce: string }, number];
  oauth_listen_wait: [{ timeoutSecs: number }, string];
  oauth_listen_cancel: [void, void];

  "plugin:opener|open_url": [{ url: string }, void];
}

type Args<K extends keyof Commands> = Commands[K][0] extends void ? [] : [args: Commands[K][0]];

/** `invoke`, with the command name, its arguments and its reply checked by TypeScript. */
export function call<K extends keyof Commands>(command: K, ...args: Args<K>): Promise<Commands[K][1]> {
  return invoke<Commands[K][1]>(command, ...(args as [Record<string, unknown>?]));
}
