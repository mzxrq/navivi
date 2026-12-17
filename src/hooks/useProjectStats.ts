import { useEffect, useRef, useState } from "react";
import { join } from "@tauri-apps/api/path";
import { readTextFile } from "@tauri-apps/plugin-fs";
import { call } from "../services/backend";

export type ProjectStats = { stops?: number; bytes?: number };

/** Stop count and folder size of each project folder, loaded once per path after the cards are drawn. */
export function useProjectStats(paths: string[]): Record<string, ProjectStats> {
  const [stats, setStats] = useState<Record<string, ProjectStats>>({});
  const asked = useRef(new Set<string>());
  const key = paths.join("\n");

  useEffect(() => {
    for (const path of paths) {
      if (asked.current.has(path) || /\.(nvv|zip)$/i.test(path)) continue;
      asked.current.add(path);
      const put = (patch: ProjectStats) => setStats((prev) => ({ ...prev, [path]: { ...prev[path], ...patch } }));
      join(path, "job_config.json")
        .then(readTextFile)
        .then((text) => {
          const waypoints = JSON.parse(text).waypoints;
          if (Array.isArray(waypoints)) put({ stops: waypoints.length });
        })
        .catch(() => {});
      call("folder_size", { path }).then((bytes) => put({ bytes }), () => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return stats;
}
