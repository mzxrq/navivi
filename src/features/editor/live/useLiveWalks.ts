import { useCallback, useEffect, useRef, useState } from "react";
import { callSidecarUtility } from "../../../services/sidecar";
import type { LiveWalk } from "./livePage";

/** Asks Python which walks can play live and which videos have an old color. */
export async function askLiveWalks(projectDir: string): Promise<LiveWalk[]> {
  const reply = await callSidecarUtility<{ walks: LiveWalk[] }>("live_walks", { job_config: `${projectDir}/job_config.json` });
  if (!reply.success) throw new Error(reply.error);
  return reply.walks;
}

const NONE: LiveWalk[] = [];

/** The open project's walks; asked again when `made` changes (its videos were made again) or by `refresh`. Without an answer every walk stays its video. */
export function useLiveWalks(projectDir: string, made: string) {
  const [found, setFound] = useState({ dir: "", walks: NONE });
  const asked = useRef(0);
  const refresh = useCallback(async () => {
    const ask = ++asked.current;
    const walks = projectDir ? await askLiveWalks(projectDir).catch(() => NONE) : NONE;
    if (ask === asked.current) setFound((old) => (old.dir === projectDir && JSON.stringify(old.walks) === JSON.stringify(walks) ? old : { dir: projectDir, walks }));
  }, [projectDir]);
  useEffect(() => {
    void refresh();
    return () => void asked.current++;
  }, [refresh, made]);
  return { walks: found.dir === projectDir ? found.walks : NONE, refresh };
}
