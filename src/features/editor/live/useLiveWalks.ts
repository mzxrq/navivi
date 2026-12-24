import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import { callSidecarUtility } from "../../../services/sidecar";
import type { LiveWalk } from "./livePage";

/** Asks Python which walks can play live and which videos have an old color. */
export async function askLiveWalks(projectDir: string): Promise<LiveWalk[]> {
  const reply = await callSidecarUtility<{ walks: LiveWalk[] }>("live_walks", { job_config: `${projectDir}/job_config.json` });
  if (!reply.success) throw new Error(reply.error);
  return reply.walks;
}

const NONE: LiveWalk[] = [];
let found = { dir: "", walks: NONE };
const listeners = new Set<() => void>();
const subscribe = (l: () => void) => (listeners.add(l), () => void listeners.delete(l));
function keep(dir: string, walks: LiveWalk[]) {
  if (found.dir === dir && JSON.stringify(found.walks) === JSON.stringify(walks)) return;
  found = { dir, walks };
  listeners.forEach((l) => l());
}

/** The last answer about this project's walks, whoever asked; null before the first. */
export function useKnownWalks(dir: string): LiveWalk[] | null {
  const last = useSyncExternalStore(subscribe, () => found);
  return last.dir === dir ? last.walks : null;
}

/** The open project's walks; asked again when `made` changes (its videos were made again) or by `refresh`. Without an answer every walk stays its video. */
export function useLiveWalks(projectDir: string, made: string) {
  const walks = useKnownWalks(projectDir) ?? NONE;
  const asked = useRef(0);
  const refresh = useCallback(async () => {
    if (!projectDir) return;
    const ask = ++asked.current;
    const answer = await askLiveWalks(projectDir).catch(() => NONE);
    if (ask === asked.current) keep(projectDir, answer);
  }, [projectDir]);
  useEffect(() => {
    void refresh();
    return () => void asked.current++;
  }, [refresh, made]);
  return { walks, refresh };
}
