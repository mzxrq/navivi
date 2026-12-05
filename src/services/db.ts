import {
  DbError,
  DbLegacyImport,
  DbProjectInput,
  DbProjectPatch,
  DbProjectQuery,
  DbVersion,
  ProjectSettings,
} from "../types";
import { call } from "./backend";

type RouteCache = Record<string, [number, number][]>;

export function isDbError(value: unknown): value is DbError {
  return Boolean(
    value && typeof value === "object" && "code" in value && "message" in value,
  );
}

const projects = {
  upsert: (input: DbProjectInput) => call("project_upsert", { input }),
  get: (id: string) => call("project_get", { id }),
  list: (query: DbProjectQuery = {}) => call("project_list", { query }),
  update: (id: string, patch: DbProjectPatch) =>
    call("project_update", { id, patch }),
  touchOpened: (id: string) => call("project_touch_opened", { id }),
  forgetOpened: (id: string) => call("project_forget_opened", { id }),
  importLegacy: (data: DbLegacyImport) =>
    call("project_import_legacy", { data }),
};

const settings = {
  get: (projectId: string) =>
    call("settings_get", { projectId }),
  put: (projectId: string, value: ProjectSettings) =>
    call("settings_put", { projectId, settings: value }),
  /** JSON merge patch: nested objects merge, `null` removes a key. */
  patch: (projectId: string, patch: Partial<Record<keyof ProjectSettings, unknown>>) =>
    call("settings_patch", { projectId, patch }),
  reset: (projectId: string, defaults: ProjectSettings) =>
    call("settings_put", { projectId, settings: defaults }),
};

const versions = {
  create: (version: DbVersion) => call("version_create", { version }),
  list: (projectId: string) => call("version_list", { projectId }),
  get: (projectId: string, id: string) =>
    call("version_get", { projectId, id }),
  rename: (projectId: string, id: string, label: string) =>
    call("version_rename", { projectId, id, label }),
  delete: (projectId: string, id: string) =>
    call("version_delete", { projectId, id }),
};

const routeCache = {
  getAll: (projectId: string) => call("route_cache_get_all", { projectId }),
  /** Makes the stored cache exactly `entries`. */
  replace: (projectId: string, entries: RouteCache) =>
    call("route_cache_replace", { projectId, entries }),
};

const appSettings = {
  get: <T = unknown>(key: string) => call("app_setting_get", { key }) as Promise<T | null>,
  set: (key: string, value: unknown) => call("app_setting_set", { key, value }),
};

export const db = { projects, settings, versions, routeCache, appSettings };
