import { useEffect, useState } from "react";
import { fetchRenderEstimate, RenderEstimate } from "../services/renderEstimate";
import { callSidecar } from "../services/sidecar";

let speedTested = false; // once per app start, also when it failed

export function useRenderEstimate(projectDir: string | undefined, enabled: boolean, refreshKey: unknown) {
  const [estimate, setEstimate] = useState<RenderEstimate | null>(null);
  const [measuring, setMeasuring] = useState(false);

  useEffect(() => {
    if (!enabled || !projectDir) return;
    let cancelled = false;
    const ask = async () => {
      const result = await fetchRenderEstimate(projectDir);
      if (!cancelled && result) setEstimate(result);
      return result;
    };
    const timer = setTimeout(async () => {
      const first = await ask();
      if (cancelled || speedTested || !first?.needs_speed_test) return;
      speedTested = true;
      setMeasuring(true);
      const { success } = await callSidecar("speed_test");
      setMeasuring(false);
      if (success) await ask();
    }, 1500);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [enabled, projectDir, refreshKey]);

  return { estimate, measuring };
}
