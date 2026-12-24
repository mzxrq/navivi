import { useEffect, useRef } from "react";
import { useWorkspace } from "./useWorkspace";
import { useUI } from "./useUI";
import { t } from "@lingui/core/macro";
export function useAutoSave() {
    const { settings, metadata, waypoints, isDirty, dirtyRevision, saveProject } = useWorkspace();
    const { showToast, currentView, editorMode } = useUI();
    const isNew = !metadata?.directory_path;
    const waits = isNew && (currentView !== "editor" || !waypoints.length); // no folder for a project nobody started
    const now = isNew && editorMode === "timeline"; // nothing can be made for the video without a folder
    const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const saveProjectRef = useRef(saveProject);
    const showToastRef = useRef(showToast);
    const savingRef = useRef(false);

    saveProjectRef.current = saveProject;
    showToastRef.current = showToast;

    useEffect(() => {
        // no unsaved changes, happy life
        if (!isDirty || waits) return;
        const intervalSeconds = settings.auto_save_interval ?? 3;
        if (intervalSeconds === 0 && !now) return; // if set as 0 = autosave disabled

        const save = async () => {
            // An edit made during a save restarts this effect; wait for that save instead of dropping the new one.
            if (savingRef.current) {
                timeoutRef.current = setTimeout(save, 500);
                return;
            }
            savingRef.current = true;
            try {
                await saveProjectRef.current(undefined, undefined, undefined, false);
            } catch (error) {
                console.error("Auto-save failed:", error);
                showToastRef.current(t`Auto-save failed`, "error");
            } finally {
                savingRef.current = false;
            }
        };
        // each new edit restarts the wait
        timeoutRef.current = setTimeout(save, now ? 0 : intervalSeconds * 1000);
        return () => {
            if (timeoutRef.current) clearTimeout(timeoutRef.current);
        };
    }, [isDirty, dirtyRevision, metadata?.directory_path, waits, now, settings.auto_save_interval]);
}
