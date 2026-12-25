import { beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";

const m = vi.hoisted(() => ({
  log: [] as string[],
  on: {} as Record<string, (e: { payload: any }) => void>,
  start: async () => "Rendering" as string,
  setup: vi.fn(),
  vc: vi.fn(),
}));
vi.mock("@tauri-apps/api/event", () => ({
  listen: async (name: string, on: any) => {
    m.log.push(`listen ${name}`);
    m.on[name] = on;
    return () => void (delete m.on[name], m.log.push(`off ${name}`));
  },
}));
vi.mock("../../src/services/backend", () => ({
  call: async (name: string, args?: any) => {
    m.log.push(args ? `${name} ${JSON.stringify(args)}` : name);
    return name === "start_render" ? m.start() : "Cancelled";
  },
}));
vi.mock("../../src/services/setup", async (original) => ({ ...(await original<any>()), announceSetupRequired: m.setup, announceVcRuntimeMissing: m.vc }));

import { fullRender } from "../../src/services/fullRender";

const progress = vi.fn();
const tick = () => new Promise((r) => setTimeout(r));
const send = (name: string, payload: string) => m.on[name]({ payload });
const listeners = ["render-log", "render-error", "render-finish"];

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.clearAllMocks();
  Object.assign(m, { log: [], on: {}, start: async () => "Rendering" });
});

it("starts once it can hear the run, tells how far it is, and stops listening at the end", async () => {
  const { done } = fullRender("C:/p", { onProgress: progress });
  await tick();
  expect(m.log).toEqual([...listeners.map((l) => `listen ${l}`), 'start_render {"configPath":"C:/p/job_config.json"}']);
  send("render-error", 'NAVIVI_STAGES [{"id":"gps","label":"GPS"},{"id":"route","label":"Route"}]');
  send("render-error", "[00:01] [1/2] Parsing GPS track...");
  expect(progress).toHaveBeenLastCalledWith({ stage: "gps", done: 0, total: 0, warnings: [] });
  send("render-error", "[00:03] [2/2] Rendering route...");
  send("render-error", "[00:05] [2/2] Leg 2/5");
  send("render-error", 'NAVIVI_WARNING {"code":"voice","detail":"Kada"}');
  expect(progress).toHaveBeenLastCalledWith({ stage: "route", done: 2, total: 5, warnings: [{ code: "voice", detail: "Kada" }] });
  send("render-finish", "Success");
  await done;
  expect(Object.keys(m.on)).toEqual([]);
});

it("makes everything again when asked to", async () => {
  const { done } = fullRender("C:/p", { force: true, onProgress: progress });
  await tick();
  expect(m.log).toContain('start_render {"configPath":"C:/p/job_config.json","force":true}');
  send("render-finish", "Success");
  await done;
});

it("a failed run says its last error", async () => {
  const { done } = fullRender("C:/p", { onProgress: progress });
  const failed = expect(done).rejects.toThrow("No voice engine");
  await tick();
  send("render-log", "{");
  send("render-log", '"success": false, "error": "No voice engine"');
  send("render-log", "}");
  send("render-finish", "Failed");
  await failed;
  expect(Object.keys(m.on)).toEqual([]);
});

it("cancelled while it runs, and before it began", async () => {
  const run = fullRender("C:/p", { onProgress: progress });
  const stopped = expect(run.done).rejects.toThrow("Process was cancelled");
  await tick();
  run.cancel();
  expect(m.log).toContain("cancel_render");
  send("render-finish", "Cancelled");
  await stopped;

  m.log = [];
  const early = fullRender("C:/p", { onProgress: progress });
  early.cancel();
  await expect(early.done).rejects.toThrow("Process was cancelled");
  expect(m.log.join()).not.toContain("start_render");
  expect(Object.keys(m.on)).toEqual([]);
});

it.each([["SETUP_REQUIRED", "setup"], ["VC_RUNTIME_MISSING", "vc"]] as const)("%s opens its own screen", async (error, screen) => {
  m.start = () => Promise.reject(error);
  await expect(fullRender("C:/p", { onProgress: progress }).done).rejects.toThrow(error);
  expect(m[screen]).toHaveBeenCalledOnce();
  expect(Object.keys(m.on)).toEqual([]);
});
