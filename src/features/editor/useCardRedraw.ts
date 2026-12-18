import { useEffect, useRef } from "react";
import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../hooks/useWorkspace";
import { useUI } from "../../hooks/useUI";
import { callSidecar } from "../../services/sidecar";
import { refreshMedia } from "./player";

/** After Text size changes (`hud.text_scale`): save it, have Python draw the card pictures again at the new size, and show them. */
export function useCardRedraw() {
  const { settings, metadata, saveProject, setTimeline } = useWorkspace();
  const { showToast } = useUI();
  const scale = Number(settings.hud?.text_scale) || 1;
  const drawn = useRef(scale);
  useEffect(() => {
    if (scale === drawn.current) return;
    drawn.current = scale;
    const dir = metadata.directory_path;
    void (async () => {
      try {
        await saveProject(); // Python reads the size from job_config.json
        const reply = await callSidecar("redraw_cards", { job_config: `${dir}/job_config.json` });
        if (!reply.success) throw new Error(reply.error);
        refreshMedia();
        setTimeline((prev) => ({ ...prev })); // a new object so the preview loads the pictures again
      } catch (e) {
        showToast(t`Could not redraw the cards: ${String(e instanceof Error ? e.message : e)}`, "error");
      }
    })();
  }, [scale]);
}
