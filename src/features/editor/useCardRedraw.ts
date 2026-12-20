import { useEffect, useRef } from "react";
import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../hooks/useWorkspace";
import { useUI } from "../../hooks/useUI";
import { callSidecar } from "../../services/sidecar";
import { readTextFile } from "@tauri-apps/plugin-fs";
import { redrawnCards } from "./cards";
import { refreshMedia } from "./player";

/** Runs `task` for the latest value, one run at a time: a value that arrives meanwhile is run once more afterwards, the ones between are skipped. */
export function latestOnly<T>(task: (value: T) => Promise<void>, initial: T): (value: T) => void {
  let done = initial;
  let latest = initial;
  let running = false;
  return (value) => {
    latest = value;
    if (running) return;
    running = true;
    void (async () => {
      try {
        while (done !== latest) {
          done = latest;
          await task(done);
        }
      } finally {
        running = false;
      }
    })();
  };
}

/** After Text size or the card look changes (`hud.text_scale`, `hud.cards`): save it, have Python draw the card pictures again at the new size, and show them. */
export function useCardRedraw() {
  const { settings, metadata, saveProject, setTimeline, timeline } = useWorkspace();
  const { showToast } = useUI();
  const key = JSON.stringify({ text_scale: Number(settings.hud?.text_scale) || 1, cards: settings.hud?.cards ?? null });
  const cardTraces = (timeline?.overlays ?? []).flatMap((o) => (o.card ? [o.card.trace] : []));
  const live = useRef({ dir: metadata.directory_path, saveProject, setTimeline, showToast, cardTraces });
  live.current = { dir: metadata.directory_path, saveProject, setTimeline, showToast, cardTraces };
  const run = useRef<((v: string) => void) | null>(null);
  run.current ??= latestOnly(async () => {
    const { dir, saveProject: save, setTimeline: set, showToast: toast } = live.current;
    try {
      await save(); // Python reads the size from job_config.json
      const reply = await callSidecar("redraw_cards", { job_config: `${dir}/job_config.json` });
      if (!reply.success) throw new Error(reply.error);
      refreshMedia();
      const sizes: Record<string, Record<string, [number, number]>> = {};
      for (const path of new Set(live.current.cardTraces)) {
        const file = JSON.parse(await readTextFile(path)) as { cards?: { name: string; width: number; height: number }[] };
        sizes[path] = Object.fromEntries((file.cards ?? []).map((c) => [c.name, [Number(c.width) || 0, Number(c.height) || 0] as [number, number]]));
      }
      set((prev) => redrawnCards(prev, sizes)); // a new object so the preview loads the pictures again
    } catch (e) {
      toast(t`Could not redraw the cards: ${String(e instanceof Error ? e.message : e)}`, "error");
    }
  }, key);
  useEffect(() => run.current!(key), [key]);
}
