import { t } from "@lingui/core/macro";
import { i18n } from "@lingui/core";
import { useRef, useState } from "react";
import { useUI } from "../../../../hooks/useUI";
import { useWorkspace } from "../../../../hooks/useWorkspace";
import { aiEngine, isOnlineEngine } from "../../../../services/ai/engine";
import { PROVIDERS } from "../../../../services/ai/providers";
import { fetchLegScripts } from "../../../../services/legScripts";
import { legOf } from "../../../../services/narrationPrompt";
import { checkModelExists, generateWaypointScriptStream } from "../../../../services/ollamaApi";
import { resolveNarrationLanguage } from "../../../../utils/narrationLanguage";
import { call } from "../../../../services/backend";

/** Writing a stop's narration (AI, or the way read off the route). Held by the editor, so Cancel survives a tab switch. */
export function useStopScripts(wpId: string, isStart: boolean, routeDirections: boolean) {
  const { waypoints, setWaypoints, updateWaypoint, metadata, settings, saveProject } = useWorkspace();
  const { showToast } = useUI();
  const [thoughtProcess, setThoughtProcess] = useState("");
  const abortControllerRef = useRef<AbortController | null>(null);
  // These run only from the open editor, where the stop exists.
  const wp = waypoints.find((w) => w.id === wpId)!;
  const wpIndex = waypoints.findIndex((w) => w.id === wpId);

  // "Whole route first": the arriving script is the way here, read off the route (no AI); the description gets its opening line.
  const writeDirections = async () => {
    updateWaypoint(wp.id, { generatingScriptType: "arriving" });
    try {
      await saveProject(undefined, undefined, undefined, false);
      const reply = await fetchLegScripts(metadata.directory_path);
      if (!reply.success) {
        if (!reply.cancelled) showToast(reply.error, "error");
        return;
      }
      const row = reply.scripts.find((s) => s.id === wp.id);
      if (!row?.arriving && !row?.attraction) {
        showToast(t`No route leads to this stop, so there is no way to describe.`, "warning");
        return;
      }
      updateWaypoint(wp.id, {
        ...(row.arriving ? { arrivingNarration: row.arriving } : {}),
        ...(row.attraction ? { attractionNarration: row.attraction } : {}),
      });
      if (!row.arriving) showToast(t`No route leads to this stop; only its description's opening line was added.`, "info");
    } catch (e) {
      showToast(String(e), "error");
    } finally {
      updateWaypoint(wp.id, { generatingScriptType: null });
    }
  };

  const handleGenerateScript = async (type: "arriving" | "attraction", prompt: string) => {
    if (type === "arriving" && routeDirections) return writeDirections();
    const engine = aiEngine(settings);

    abortControllerRef.current?.abort();
    abortControllerRef.current = new AbortController();

    try {
      setThoughtProcess("");
      updateWaypoint(wp.id, { generatingScriptType: type });

      if (!(await checkModelExists(engine))) {
        showToast(
          isOnlineEngine(engine)
            ? t`Add your ${PROVIDERS[engine.provider].label} API key in Settings > AI models`
            : t`Model "${engine}" not found. Please install it from the App Settings`,
          "error",
        );
        updateWaypoint(wp.id, { generatingScriptType: null });
        return;
      }

      updateWaypoint(wp.id, type === "arriving" ? { arrivingNarration: "" } : { attractionNarration: "" });

      await generateWaypointScriptStream(
        wp.name,
        prompt,
        engine,
        metadata.theme || "",
        (chunk) => {
          setWaypoints((prev) =>
            prev.map((w) =>
              w.id !== wp.id
                ? w
                : type === "arriving"
                  ? { ...w, arrivingNarration: chunk }
                  : { ...w, attractionNarration: chunk },
            ),
          );
        },
        wp.lat,
        wp.lng,
        wp.images || [],
        (thoughtChunk) => setThoughtProcess(thoughtChunk),
        type,
        isStart,
        abortControllerRef.current.signal,
        {
          previous: waypoints[wpIndex - 1]?.name,
          next: waypoints[wpIndex + 1]?.name,
          index: wpIndex,
          total: waypoints.length,
          stops: waypoints.map((w) => w.name),
          otherScript: type === "arriving" ? wp.attractionNarration : wp.arrivingNarration,
          otherStops: waypoints.filter((w) => w.id !== wp.id).map((w) => (type === "arriving" ? w.arrivingNarration : w.attractionNarration) ?? ""),
          language: resolveNarrationLanguage(settings.narration_language, waypoints.flatMap((w) => [w.name, w.arrivingNarration ?? "", w.attractionNarration ?? ""]), i18n.locale),
          ...legOf(waypoints, wpIndex),
        },
      );
    } catch (err: any) {
      if (err.name !== "AbortError") {
        console.error("Script generation failed:", err);
        showToast(err.message || t`Failed to generate script`, "error");
      }
    } finally {
      updateWaypoint(wp.id, { generatingScriptType: null });
    }
  };

  const cancelGeneration = () => {
    updateWaypoint(wp.id, { generatingScriptType: null });
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    call("cancel_python_blueprint").catch(console.error);
  };

  return { thoughtProcess, handleGenerateScript, cancelGeneration };
}
