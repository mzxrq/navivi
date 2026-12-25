import { announceSetupRequired, isSetupRequired } from "./setup";
import { call } from "./backend";
import type { DraftPart, Job } from "./background";

// The Python sidecar (src-tauri/src-python/main.py), reached through the Rust command `run_python_blueprint`.
//
// Rust tracks ONE blueprint process: starting another kills the running one, and the killed call rejects with
// "Process was cancelled". That is deliberate (one heavy job at a time), so callers get it as `cancelled: true`
// and must not show it as an error. Identical overlapping requests can share one run with `callSidecarShared`.
//
// The Rust command names its arguments `action` and `payload`; they are really argv[1] and argv[2]:
//  - utility modes (`get_furigana`, `tts_voices_list`, ...): `action` is the mode and `payload` its input;
//  - pipeline stages (`tts-all`, `concat`, ...): `action` is the path of job_config.json and `payload` the mode,
//    which `runStage` spells out.

export type SidecarReply<T> = ({ success: true } & T) | { success: false; error: string; cancelled?: boolean };

const CANCELLED = /process was cancelled/i;

// A failed run's text is main.py's JSON result (see failure_text in commands/python.rs): its "error" is the message to show.
const messageOf = (e: unknown) => {
  const text = e instanceof Error ? e.message : String(e);
  const reply = parseReply<object>(text);
  return !reply.success && !reply.error.startsWith("The media pipeline returned an unexpected reply") ? reply.error : text;
};

// main.py ends stdout with one JSON result, on one line or indented over several (project modes); anything before it is noise.
export function parseReply<T>(stdout: string): SidecarReply<T> {
  const text = stdout.trim();
  const last = text.split("\n").pop()?.trim() ?? "";
  const candidates = [last, text.slice(text.lastIndexOf("\n{") + 1)];
  for (const candidate of candidates) {
    try {
      const parsed = JSON.parse(candidate);
      if (parsed && typeof parsed === "object" && typeof parsed.success === "boolean") return parsed;
    } catch {
      // try the next form
    }
  }
  // Show what came back (a library's stray print, a crash message) so the toast says more than "unexpected".
  const seen = last ? `: ${last.length > 300 ? `${last.slice(0, 300)}…` : last}` : " (it printed nothing)";
  return { success: false, error: `The media pipeline returned an unexpected reply${seen}` };
}

// A pipeline stage run on a project: resolves with the process's stdout, rejects with its error text.
export function runStage(configPath: string, mode: string): Promise<string> {
  return call("run_python_blueprint", { action: configPath, payload: mode }).catch((e) => {
    if (isSetupRequired(e)) announceSetupRequired();
    throw messageOf(e);
  });
}

export type DraftReply = {
  parts: DraftPart[]; jobs: Job[]; page_layout?: boolean;
  /** When Python began to look (of two lists the later one is right), and whether this PC has room to make two parts at once. */
  at?: number; two_at_once?: boolean;
  /** Seconds: of each walk's recording, by number; per second of video, by export size. `measured`: all of it timed on this PC. */
  record_seconds?: Record<string, number>; export_rates?: Record<string, number>; measured?: boolean;
};

/** One part of the draft timeline, in the background's own process slot; answers with the whole list as it is then, rejects with the error's text. */
export async function makePart(projectDir: string, step: string): Promise<DraftReply> {
  const reply = parseReply<DraftReply>(
    await call("run_python_background", { action: `${projectDir}/job_config.json`, payload: `make ${step}` }).catch((e) => {
      if (isSetupRequired(e)) announceSetupRequired();
      throw messageOf(e);
    }),
  );
  if (!reply.success) throw reply.error;
  return reply;
}

// Read-only modes: Rust runs them beside the tracked process (`run_python_utility`, same list as UTILITY_MODES in commands/python.rs), so asking
// for the voice list on mount neither cancels another screen's request nor stops a running stage.
const READ_ONLY_MODES = new Set([
  "extract_words", "extract_place_words", "get_furigana",
  "tts_voices_list", "tts_engines", "tts_cache_info", "system_info", "list_fonts", "overview_length", "overview_cues", "tts_voice_preview", "scene_list", "scene_list_check", "card_styles", "components_list", "addons_list", "layout_preview",
  "addon_install", "addon_remove", "addon_enable", "addon_catalog", "addon_install_catalog", "addon_action", "estimate", "speed_test", "convert_images", "redraw_cards", "photo_board_spec", "live_walks", "draft_timeline",
]);

// A utility mode with its input (a string is passed as is, anything else as JSON); never throws.
export async function callSidecar<T>(mode: string, input: string | object = {}): Promise<SidecarReply<T>> {
  const payload = typeof input === "string" ? input : JSON.stringify(input);
  try {
    const command = READ_ONLY_MODES.has(mode) ? "run_python_utility" : "run_python_blueprint";
    return parseReply<T>(await call(command, { action: mode, payload }));
  } catch (e) {
    if (isSetupRequired(e)) announceSetupRequired();
    const error = messageOf(e);
    return { success: false, error, cancelled: CANCELLED.test(error) };
  }
}

// Engine installs (`tts_install_*`, `comfyui_install`, `ollama_install`) run in a process slot of their own, so later calls
// (the voice list, a preview, a render stage) neither stop them nor are stopped by them. Progress arrives as `install-log` events.
export async function callSidecarInstall<T>(mode: string): Promise<SidecarReply<T>> {
  try {
    return parseReply<T>(await call("run_python_install", { action: mode, payload: "{}" }));
  } catch (e) {
    if (isSetupRequired(e)) announceSetupRequired();
    const error = messageOf(e);
    return { success: false, error, cancelled: CANCELLED.test(error) };
  }
}

// Read-only modes (`extract_words`, `get_furigana`) run beside the tracked process, so they never kill another job.
export async function callSidecarUtility<T>(mode: string, input: string | object = {}): Promise<SidecarReply<T>> {
  const payload = typeof input === "string" ? input : JSON.stringify(input);
  try {
    return parseReply<T>(await call("run_python_utility", { action: mode, payload }));
  } catch (e) {
    if (isSetupRequired(e)) announceSetupRequired();
    return { success: false, error: messageOf(e) };
  }
}

// An enabled add-on's own quick call / install (`action_<action>` / `setup_<action>` on its class); no per-feature mode needed.
export const callAddon = <T>(addonId: string, action: string, payload: object = {}) =>
  callSidecarUtility<T>("addon_action", { addonId, action, payload });
export const callAddonSetup = <T>(addonId: string, action: string) =>
  call("run_python_install", { action: "addon_setup", payload: JSON.stringify({ addonId, action }) })
    .then((out) => parseReply<T>(out), (e): SidecarReply<T> => ({ success: false, error: messageOf(e), cancelled: CANCELLED.test(messageOf(e)) }));

const running = new Map<string, Promise<SidecarReply<never>>>();

// Like callSidecar, but a request identical to one still running waits for that run instead of starting another
// (which would kill it). Meant for read-only modes that screens ask for on every mount.
export function callSidecarShared<T>(mode: string, input: string | object = {}): Promise<SidecarReply<T>> {
  const key = `${mode}\u0000${typeof input === "string" ? input : JSON.stringify(input)}`;
  let run = running.get(key);
  if (!run) {
    run = callSidecar<never>(mode, input).finally(() => running.delete(key));
    running.set(key, run);
  }
  return run as Promise<SidecarReply<T>>;
}

let ramGb: Promise<number | undefined> | undefined;

// The PC's RAM never changes within a session, so the sidecar is asked once (and a failed or cancelled ask is retried).
export function systemRamGb(): Promise<number | undefined> {
  ramGb ??= callSidecarShared<{ ram_total_gb: number }>("system_info", "").then((reply) => {
    if (reply.success) return reply.ram_total_gb;
    ramGb = undefined;
    return undefined;
  });
  return ramGb;
}
