// Left out of a video that was still made: one `NAVIVI_WARNING {"code", "detail"}` line (services/logger/progress.py).
export interface RenderWarning {
  code: "voice" | "music" | "sound" | "subtitles" | "logo" | "overlay" | "noise";
  detail: string;
}

const WARNING_PREFIX = "NAVIVI_WARNING ";

/** The list with this warning (the JSON after the prefix) added once; unchanged when it can't be read. */
export function addWarning(list: RenderWarning[], json: string): RenderWarning[] {
  try {
    const { code, detail = "" } = JSON.parse(json);
    if (!["voice", "music", "sound", "subtitles", "logo", "overlay", "noise"].includes(code) || typeof detail !== "string") return list;
    return list.some((w) => w.code === code && w.detail === detail) ? list : [...list, { code, detail }];
  } catch {
    return list;
  }
}

/** What a run of the pipeline has said so far, as far as the app shows it. */
export interface PipelineLogState {
  warnings: RenderWarning[];
  stages: string[]; // the ids the pipeline sends first (`NAVIVI_STAGES`, tracker.announce): stage n is the n-th
  stage: number;
  detail: string; // the stage's newest line after its first
  error: string | null;
  inTraceback: boolean;
  result: string[] | null; // main.py's JSON answer, while its lines come in
}

export const emptyPipelineLog = (): PipelineLogState => ({ warnings: [], stages: [], stage: 0, detail: "", error: null, inTraceback: false, result: null });

const STAGES_PREFIX = "NAVIVI_STAGES ";
const TRACKER_RE = /^\[\d{2,}:\d{2}\](?:\s*\[(\d+)\/\d+\])?\s*(.*)$/;
const ERROR_RE = /\[ERROR\]|\[CRITICAL\]|\b\w*(?:error|exception)\b/i;
const WARNING_RE = /\[WARNING\]|\bwarning\b|low ram/i;

const parsed = (json: string) => {
  try {
    return JSON.parse(json);
  } catch {
    return null;
  }
};

/** The "3/5" of the newest line of the current stage; 0 of 0 when it has none. */
export function stageCount(state: PipelineLogState): { done: number; total: number } {
  const m = state.detail.match(/(\d+)\s*\/\s*(\d+)/);
  return { done: Number(m?.[1] ?? 0), total: Number(m?.[2] ?? 0) };
}

export const stageId = (state: PipelineLogState) => state.stages[state.stage - 1] ?? "";
export const lastPipelineError = (state: PipelineLogState) => state.error;

function appendLine(state: PipelineLogState, raw: string): PipelineLogState {
  const text = raw.trimEnd();
  if (text.startsWith(WARNING_PREFIX)) return { ...state, warnings: addWarning(state.warnings, text.slice(WARNING_PREFIX.length)) };

  if (state.result || text === "{") {
    const lines = [...(state.result ?? []), text];
    if (text !== "}") return { ...state, result: lines };
    const { success, error, error_type } = parsed(lines.join("\n")) ?? {};
    return { ...state, result: null, error: success === false ? (error_type ? `${error_type}: ${error ?? ""}` : error ?? "") : state.error };
  }
  if (text.startsWith(STAGES_PREFIX)) {
    const list = parsed(text.slice(STAGES_PREFIX.length));
    return Array.isArray(list) ? { ...state, stages: list.map((s) => String(s?.id)) } : state;
  }

  const tracker = text.match(TRACKER_RE);
  if (tracker) {
    const stage = Number(tracker[1] ?? 0);
    return { ...state, inTraceback: false, ...(stage > state.stage ? { stage, detail: "" } : { detail: tracker[2] }) };
  }

  if (/^Traceback \(most recent call last\)/i.test(text)) return { ...state, inTraceback: true };
  const isError = text.includes("[ERROR]") || ((state.inTraceback || ERROR_RE.test(text)) && !WARNING_RE.test(text));
  if (!text || !isError || /^\s+File "/.test(text)) return state;
  return { ...state, error: text.replace(/^.*?\[ERROR\]\s*/, "") };
}

export const appendPipelineOutput = (state: PipelineLogState, chunk: string): PipelineLogState => chunk.split(/\r\n|\r|\n/).reduce(appendLine, state);
