import { t } from "@lingui/core/macro";
import { listen } from "@tauri-apps/api/event";
import { appendPipelineOutput, emptyPipelineLog, lastPipelineError, stageCount, type RenderWarning } from "../utils/pipelineLog";
import { call } from "./backend";
import { announceSetupRequired, announceVcRuntimeMissing, isSetupRequired, isVcRuntimeMissing } from "./setup";

/** `done` of `total` things of this stage; both 0 while it does not count. */
export type FullProgress = { stage: string; done: number; total: number; warnings: RenderWarning[] };

/** Makes every part of a project in one go, for one that can't be made part by part (its walks are drawn on a page layout). */
export function fullRender(dir: string, { force, onProgress }: { force?: boolean; onProgress: (p: FullProgress) => void }) {
  const unlisten: (() => void)[] = [];
  let log = emptyPipelineLog();
  let cancelled = false;
  const stopped = () => new Error("Process was cancelled");

  const run = async () => {
    const read = (e: { payload: string }) => {
      log = appendPipelineOutput(log, e.payload);
      onProgress({ stage: log.stages[log.stages.length - 1]?.id ?? "", ...stageCount(log), warnings: log.warnings });
    };
    let finish!: (how: string) => void;
    const finished = new Promise<string>((resolve) => (finish = resolve));
    unlisten.push(await listen<string>("render-log", read));
    unlisten.push(await listen<string>("render-error", read));
    unlisten.push(await listen<string>("render-finish", (e) => finish(e.payload)));
    if (cancelled) throw stopped();
    try {
      await call("start_render", { configPath: `${dir}/job_config.json`, force: force || undefined });
    } catch (e) {
      if (isSetupRequired(e)) announceSetupRequired();
      if (isVcRuntimeMissing(e)) announceVcRuntimeMissing();
      throw e instanceof Error ? e : new Error(String(e));
    }
    const how = await finished;
    if (how === "Cancelled") throw stopped();
    if (how !== "Success") throw new Error(lastPipelineError(log) ?? t`An unknown error occurred during rendering.`);
  };

  return {
    done: run().finally(() => unlisten.forEach((off) => off())),
    cancel() {
      cancelled = true;
      call("cancel_render").catch(console.error);
    },
  };
}
