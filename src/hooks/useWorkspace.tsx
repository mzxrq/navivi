import { getCurrentWindow } from "@tauri-apps/api/window";
import { fullScreen } from "../features/editor/fullScreen";
import { join } from "@tauri-apps/api/path";
import { copyFile } from "@tauri-apps/plugin-fs";
import { t } from "@lingui/core/macro";
import {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
  useRef,
  useMemo,
  ReactNode,
} from "react";
import {
  Waypoint,
  ProjectMetadata,
  ProjectSettings,
  RouteSegment,
  RecentProjects,
  WorkspaceState,
  TimelineData,
  ProjectVersion,
} from "../types";
import {
  appConfig,
  defaultProjectSettings,
  mapDefaults,
} from "../config/constants";
import {
  saveProjectData,
  loadProjectData,
  scanProjectsOnDisk,
  loadTimelineData,
  timelineFromDraft,
  loadRouteCache,
  tidyProjectFolder,
  saveTimelineManifest,
  readRenderedOverviewNarration,
} from "../services/fileSystem";
import {
  addRecent, historyKey, mergeRecents, mergeSavedAi, metadataFromProject, pickAiSettings, shouldAdoptOverview,
  waypointsFromProject, withSaved,
} from "../utils/workspaceModel";
import { withSubLast } from "../utils/courses";
import {
  deleteProjectVersion,
  listProjectVersions,
  loadProjectVersion,
  saveProjectVersion,
} from "../services/versionHistory";
import { listRecents, syncProjectOnOpen } from "../services/projectStore";
import { db } from "../services/db";
import { apiKeySettings, legacyApiKeys, patchedApiKeys, stripApiKeys } from "../utils/apiKeys";
import { useAppApiKeys } from "./useAppApiKeys";
import { emptyTimeline, exportOptionsFrom, mergeDraft } from "../features/editor/model";
import { refreshMedia } from "../features/editor/player";
import { useHistory } from "./useHistory";
import { useUI } from "./useUI";
import { loadAddons } from "./useAddons";
import { missingAddonIds, requiredAddonIds } from "../utils/requiredAddons";
import { UnsavedChanges } from "../components/ui/UnsavedChanges";
import { emitAppEvent } from "../utils/appEvents";
import { pointerReleased } from "../utils/pointerHeld";
import { newProjectLook } from "../features/editor/cardLook";

const WorkspaceContext = createContext<WorkspaceState | undefined>(undefined);

const GLOBAL_AI_KEY = "ai_settings";
const DefaultSettings: ProjectSettings = {
  hud: { theme: "light" }, // a new project starts with the plain themed look, so banners can be added
  ...defaultProjectSettings,
  tts: { engine: "kokoro" }, // the built-in voice; a project without the key predates it and means Irodori
  start_coords: mapDefaults.startCoords,
};

const DefaultMetadata: ProjectMetadata = {
  project_id: ``,
  user_id: appConfig.defaultUserId,
  project_name: appConfig.defaultProjectName,
  created_at: "",
  status: "initialized",
  directory_path: "",
  thumbnail_path: "",
};

const getDefaultTimeline = (): TimelineData => emptyTimeline();

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { editorMode, isRendering, showToast } = useUI();
  const [isDirty, setIsDirtyState] = useState(false);
  const [isProjectLoading, setIsProjectLoading] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const dirtyRevisionRef = useRef(0);
  const resetCountRef = useRef(0); // bumped by a reset or a load, so a late my-look read cannot touch a newer workspace
  // Every edit bumps this, so autosave can tell "still the same unsaved edit" from "edited again".
  const [dirtyRevision, setDirtyRevision] = useState(0);
  // The window's close handler reads this instead of the state: "Don't Save" clears the flag and closes in the same tick,
  // before a re-render could hand the handler the new value, and it used to open a second "unsaved changes" dialog.
  const isDirtyRef = useRef(false);
  const setIsDirty = useCallback((dirty: boolean) => {
    if (dirty) {
      dirtyRevisionRef.current += 1;
      setDirtyRevision(dirtyRevisionRef.current);
    }
    isDirtyRef.current = dirty;
    setIsDirtyState(dirty);
  }, []);

  const {
    state: waypoints,
    set: _setWaypoints,
    undo: _undoMap,
    redo: _redoMap,
    canUndo: canUndoMap,
    canRedo: canRedoMap,
    reset: resetWaypointHistory,
  } = useHistory<Waypoint[]>([], 50);

  // Sub course stops stay after the main ones (utils/courses.ts).
  const setWaypoints = useCallback(
    (action: React.SetStateAction<Waypoint[]>) => {
      _setWaypoints((prev) => withSubLast(typeof action === "function" ? action(prev) : action));
      setIsDirty(true);
    },
    [_setWaypoints],
  );

  const undoMap = useCallback(() => {
    _undoMap();
    setIsDirty(true);
  }, [_undoMap]);
  const redoMap = useCallback(() => {
    _redoMap();
    setIsDirty(true);
  }, [_redoMap]);

  const {
    state: timeline,
    set: _setTimeline,
    undo: _undoTimeline,
    redo: _redoTimeline,
    amend: amendTimeline,
    canUndo: canUndoTimeline,
    canRedo: canRedoTimeline,
    reset: resetTimelineHistory,
  } = useHistory<TimelineData>(getDefaultTimeline(), 50);
  const timelineRef = useRef(timeline);
  timelineRef.current = timeline;
  // The project the timeline in memory belongs to, so a reload after a render keeps its looks.
  const timelineDirRef = useRef<string | null>(null);
  // That project's timeline from before audio was its own object, until a save has kept it as a version.
  const beforeAudio = useRef<{ dir: string; timeline: TimelineData } | null>(null);

  const setTimeline = useCallback(
    (action: React.SetStateAction<TimelineData>) => {
      _setTimeline(action);
      setIsDirty(true);
    },
    [_setTimeline],
  );

  const undoTimeline = useCallback(() => {
    _undoTimeline();
    setIsDirty(true);
  }, [_undoTimeline]);
  const redoTimeline = useCallback(() => {
    _redoTimeline();
    setIsDirty(true);
  }, [_redoTimeline]);

  const [routeSegments, setRouteSegments] = useState<RouteSegment[]>([]);
  const [routePoints, setRoutePoints] = useState<number[][]>([]);
  const [activeWaypointId, setActiveWaypointId] = useState<string | null>(null);
  const [addToSub, setAddToSub] = useState(false); // new stops clicked on the map go to the sub course

  const [metadata, setMetadata] = useState<ProjectMetadata>(() => ({
    ...DefaultMetadata,
    created_at: new Date().toISOString(),
  }));

  const [projectSettings, setProjectSettings] = useState<ProjectSettings>(DefaultSettings);
  // The map keys are the app's, never a project's: whatever is set here loses them.
  const setSettings = useCallback((action: React.SetStateAction<ProjectSettings>) => {
    setProjectSettings((prev) => stripApiKeys(typeof action === "function" ? action(prev) : action));
  }, []);
  // The AI choices belong to the app, not to a project: they survive new and opened projects, and AI features start on.
  const [globalAi, setGlobalAi] = useState<Partial<ProjectSettings>>({ ai_features_enabled: true });
  const globalAiRef = useRef(globalAi);
  globalAiRef.current = globalAi;
  const { keys: apiKeys, update: updateApiKeys, adoptLegacy: adoptLegacyApiKeys } = useAppApiKeys();
  const settings = useMemo<ProjectSettings>(
    () => ({ ...projectSettings, ...globalAi, ...apiKeySettings(apiKeys) }),
    [projectSettings, globalAi, apiKeys],
  );

  // Until the saved choice has been read, a change made by the user is held back from the database (it would replace the whole
  // saved record with the defaults) and wins over the saved value once that arrives.
  const aiLoadedRef = useRef(false);
  const aiEarlyRef = useRef<Partial<ProjectSettings>>({});
  useEffect(() => {
    let attempts = 0;
    const load = () =>
      db.appSettings
        .get<Partial<ProjectSettings>>(GLOBAL_AI_KEY)
        .then((saved) => {
          const merged = mergeSavedAi(globalAiRef.current, saved, aiEarlyRef.current);
          aiLoadedRef.current = true;
          globalAiRef.current = merged;
          setGlobalAi(merged);
          if (Object.keys(aiEarlyRef.current).length > 0) {
            db.appSettings.set(GLOBAL_AI_KEY, merged).catch((err) => console.error("Could not save the AI settings:", err));
          }
        })
        .catch((err) => {
          console.error("Could not load the AI settings:", err);
          if (++attempts < 3) setTimeout(load, 1000 * attempts);
        });
    load();
  }, []);
  const [routingCache, setRoutingCache] = useState<
    Record<string, [number, number][]>
  >({});
  const [versions, setVersions] = useState<ProjectVersion[]>([]);
  const [projectThumbnail, setProjectThumbnail] = useState<string | null>(null);
  const thumbnailGetterRef = useRef<(() => string | null | Promise<string | null>) | null>(null);
  const registerThumbnailGetter = useCallback((fn: () => string | null | Promise<string | null>) => {
    thumbnailGetterRef.current = fn;
  }, []);

  const [recentProjects, setRecentProjects] = useState<RecentProjects[]>([]);

  // Recents come from the DB; archives/folders found on disk are appended.
  useEffect(() => {
    (async () => {
      let recents: RecentProjects[] = [];
      try {
        recents = await listRecents();
      } catch (error) {
        console.error("Failed to load recent projects:", error);
      }
      const discovered = await scanProjectsOnDisk();
      setRecentProjects((prev) => mergeRecents(prev, recents, discovered));
    })();
  }, []);

  const [isUnsavedModalOpen, setIsUnsavedModalOpen] = useState(false);
  const [unsavedAction, setUnsavedAction] = useState<(() => void) | null>(null);

  useEffect(() => {
    try {
      const appWindow = getCurrentWindow();
      const unlisten = appWindow.onCloseRequested(async (event) => {
        if (isDirtyRef.current) {
          event.preventDefault(); // Stop app from closing immediately
          setUnsavedAction(() => () => appWindow.destroy()); // Force close after choice
          setIsUnsavedModalOpen(true);
        }
      });
      return () => {
        unlisten.then((f) => f());
      };
    } catch (e) {
      console.log("Tauri window API not available in browser mode");
    }
  }, []);

  const addToRecents = useCallback(
    (name: string, path: string, thumbnailPath?: string, projectId?: string) => {
      setRecentProjects((prev) => addRecent(prev, { projectId, name, path, lastOpened: Date.now(), thumbnailPath }));
    },
    [],
  );

  const refreshVersions = useCallback(async () => {
    if (!metadata.directory_path || !metadata.project_id) {
      setVersions([]);
      return;
    }
    setVersions(
      await listProjectVersions(metadata.directory_path, metadata.project_id),
    );
  }, [metadata.directory_path, metadata.project_id]);

  const createVersion = useCallback(
    async (label = "") => {
      if (!metadata.directory_path || !metadata.project_id) return null;
      const version = await saveProjectVersion({
        projectId: metadata.project_id,
        projectName: metadata.project_name,
        label,
        waypoints,
        routeSegments,
        metadata,
        settings,
        timeline,
        routePoints,
        routingCache,
        activeWaypointId,
      });
      await refreshVersions();
      return version;
    },
    [
      activeWaypointId,
      metadata,
      refreshVersions,
      routePoints,
      routeSegments,
      routingCache,
      settings,
      timeline,
      waypoints,
    ],
  );

  const restoreVersion = useCallback(
    async (versionId: string) => {
      if (!metadata.directory_path || !metadata.project_id) return false;
      const snapshot = await loadProjectVersion(
        metadata.directory_path,
        metadata.project_id,
        versionId,
      );
      if (!snapshot) return false;

      resetWaypointHistory(snapshot.waypoints);
      resetTimelineHistory(snapshot.timeline);
      setRouteSegments(snapshot.routeSegments);
      setRoutePoints(snapshot.routePoints);
      setRoutingCache(snapshot.routingCache);
      setActiveWaypointId(snapshot.activeWaypointId);
      setMetadata({
        ...snapshot.metadata,
        project_id: metadata.project_id,
        directory_path: metadata.directory_path,
        status: "restored",
      });
      setSettings(snapshot.settings);
      setIsDirty(true);
      return true;
    },
    [
      metadata.directory_path,
      metadata.project_id,
      resetTimelineHistory,
      resetWaypointHistory,
      metadata.project_id,
      metadata.directory_path,
    ],
  );

  const removeVersion = useCallback(
    async (versionId: string) => {
      if (!metadata.directory_path || !metadata.project_id) return false;
      const deleted = await deleteProjectVersion(
        metadata.directory_path,
        metadata.project_id,
        versionId,
      );
      if (deleted) await refreshVersions();
      return deleted;
    },
    [metadata.directory_path, metadata.project_id, refreshVersions],
  );

  const updateWaypoint = useCallback(
    (id: string, data: Partial<Waypoint>) => {
      setWaypoints((prev) =>
        prev.map((wp) => (wp.id === id ? { ...wp, ...data } : wp)),
      );
    },
    [setWaypoints],
  );

  const updateMetadata = useCallback((data: Partial<ProjectMetadata>) => {
    setMetadata((prev) => ({ ...prev, ...data }));
    setIsDirty(true);
  }, []);

  const updateSettings = useCallback((data: Partial<ProjectSettings>) => {
    const ai = pickAiSettings(data);
    if (Object.keys(ai).length > 0) {
      const next = { ...globalAiRef.current, ...ai };
      globalAiRef.current = next;
      setGlobalAi(next);
      if (aiLoadedRef.current) {
        db.appSettings.set(GLOBAL_AI_KEY, next).catch((err) => console.error("Could not save the AI settings:", err));
      } else {
        aiEarlyRef.current = { ...aiEarlyRef.current, ...ai };
      }
    }
    const keys = patchedApiKeys(data);
    if (Object.keys(keys).length > 0) updateApiKeys(keys);
    const rest = stripApiKeys(data);
    // Changing only a map key is not an edit of the project.
    if (Object.keys(rest).length === 0) return;
    setSettings((prev) => ({ ...prev, ...rest }));
    setIsDirty(true);
  }, []);

  // The folder a project was last saved to. A save that was already waiting still has the state from before it had one.
  const savedTo = useRef<{ session: number; result: Parameters<typeof withSaved>[1] } | null>(null);
  const runSave = async (
    session: number,
    overrideName?: string,
    asDuplicate?: boolean,
    safeFolderName?: string,
    recordVersion = true,
  ) => {
    // Allowed to save empty project
    if (waypoints.length === 0) {
      console.warn(
        "No waypoints to save, but saving anyway to preserve metadata.",
      );
    }

    const saveRevision = dirtyRevisionRef.current;
    const isOpen = () => session === resetCountRef.current; // not another project by now
    const known = !metadata.directory_path && savedTo.current?.session === session ? withSaved(metadata, savedTo.current.result) : metadata;
    let freshThumbnail = projectThumbnail;
    if (thumbnailGetterRef.current) {
      try {
        const t = await thumbnailGetterRef.current();
        if (t) freshThumbnail = t;
      } catch (e) {}
    }
    try {
      const before = beforeAudio.current;
      if (before && known.project_id && before.dir === known.directory_path) {
        await saveProjectVersion({
          projectId: known.project_id,
          projectName: known.project_name,
          label: t`Before the audio update`,
          waypoints,
          routeSegments,
          metadata: known,
          settings,
          timeline: before.timeline,
          routePoints,
          routingCache,
          activeWaypointId,
        });
        if (beforeAudio.current === before) beforeAudio.current = null;
      }
      const result = await saveProjectData(
        waypoints,
        routeSegments,
        known,
        settings,
        routingCache,
        overrideName,
        asDuplicate,
        safeFolderName,
        freshThumbnail,
      );

      const timelineSaved = await saveTimelineManifest(result.projectDir, result.projName, timeline, settings.caption_style, exportOptionsFrom(settings));
      // The assistant keeps its chat in the project folder: a first save or a Save As tells it where the chat now lives.
      emitAppEvent("project-saved", { dir: result.projectDir, saveAs: !!asDuplicate });

      // Functional: text typed while the save ran (title, narration) must not be put back to what it was when the save began.
      savedTo.current = { session, result };
      if (isOpen()) setMetadata((current) => withSaved(current, result));
      // Thrown only now: a retry has to know the folder this save used, or it makes another copy.
      if (!timelineSaved) throw new Error(t`Could not save the timeline`);
      if (isOpen()) setSavedAt(Date.now());
      if (isOpen() && dirtyRevisionRef.current === saveRevision) {
        isDirtyRef.current = false;
        setIsDirtyState(false);
      }

      const savedMetadata = withSaved(known, result);
      if (recordVersion)
        await saveProjectVersion({
          projectId: result.projId,
          projectName: result.projName,
          label: "Saved version",
          waypoints,
          routeSegments,
          metadata: savedMetadata,
          settings,
          timeline,
          routePoints,
          routingCache,
          activeWaypointId,
        });
      const versions = await listProjectVersions(result.projectDir, result.projId);

      console.log(`Saved successfully to: ${result.projectDir}`);
      if (isOpen()) {
        setVersions(versions);
        setProjectThumbnail(result.thumbnailPath || null);
      }
      try {
        await db.projects.touchOpened(result.projId);
      } catch (error) {
        console.error("Failed to update recents:", error);
      }
      addToRecents(result.projName, result.nvvPath || result.projectDir, result.thumbnailPath, result.projId);

      return result.projectDir;
    } catch (error) {
      console.error("Failed to save Navivi project:", error);
      throw error;
    }
  };

  // Saves run one after another. A manual save (Ctrl+S, the one before a render) used to be able to overlap an autosave, and both copy
  // files and write the database; the later call has the newer state, so it simply waits its turn.
  const saveQueue = useRef<Promise<unknown>>(Promise.resolve());
  const saveProject: WorkspaceState["saveProject"] = (...args) => {
    const session = resetCountRef.current;
    const run = saveQueue.current.then(() => runSave(session, ...args));
    saveQueue.current = run.catch(() => undefined);
    return run;
  };

  // A project that names add-ons this PC lacks still opens: Python falls back to the standard look, voice and photo moves.
  const warnMissingAddons = async (projectSettings: ProjectSettings | undefined, loaded: Waypoint[]) => {
    const needed = requiredAddonIds(projectSettings, loaded);
    if (!needed.length) return;
    const missing = missingAddonIds(needed, await loadAddons());
    if (missing.length) {
      showToast(t`This project uses add-ons that are not installed or not switched on: ${missing.join(", ")}. Until you add them in Settings > Add-ons it uses the standard look, voice and local AI model.`, "info");
    }
  };

  const loadProject = async (
    forcePath?: string,
    isFolder = false,
  ): Promise<boolean> => {
    setIsProjectLoading(true);
    try {
      const result = await loadProjectData(forcePath, isFolder);
      if (!result) return false;
      resetCountRef.current++;

      const { selectedPath } = result;
      let data = result.data;
      if (!data.project_id || !data.waypoints) {
        throw new Error("Invalid Navivi project file format.");
      }
      // A project saved by an earlier version carries the map keys; they move to the app below.
      let legacyKeys = legacyApiKeys(data.settings);

      // DB metadata/settings win; if the DB fails, open from the files alone.
      let recoveredCache: Record<string, [number, number][]> = {};
      try {
        const synced = await syncProjectOnOpen(data, selectedPath);
        data = synced.data;
        legacyKeys = { ...legacyKeys, ...synced.legacyApiKeys };
        recoveredCache = synced.routingCache;
        await tidyProjectFolder(data.directory_path);
      } catch (error) {
        console.error("Database sync failed; using project files only:", error);
        if (data.directory_path) recoveredCache = await loadRouteCache(data.directory_path);
      }
      setRoutingCache(recoveredCache);
      setRoutePoints([]); // the previous project's imported track must not leak into this one
      console.log(`Recovered ${Object.keys(recoveredCache).length} routes from cache!`);

      setMetadata(metadataFromProject(data, appConfig.defaultProjectName));

      adoptLegacyApiKeys(legacyKeys);
      if (data.settings) setSettings(data.settings);

      const loaded = waypointsFromProject(data);
      resetWaypointHistory(loaded);
      void warnMissingAddons(data.settings, loaded);
      resetTimelineHistory(getDefaultTimeline());
      timelineDirRef.current = null;
      await autoLoadTimeline(data.directory_path);

      setVersions(
        await listProjectVersions(data.directory_path || "", data.project_id),
      );

      setIsDirty(false);
      setSavedAt(typeof data.updated_at === "number" ? data.updated_at : null);
      setProjectThumbnail(data.thumbnail_path || null);
      addToRecents(
        data.project_name || appConfig.defaultProjectName,
        selectedPath,
        data.thumbnail_path,
        data.project_id,
      );

      return true;
    } catch (error) {
      console.error("Failed to load project:", error);
      throw error;
    } finally {
      setIsProjectLoading(false);
    }
  };

  const resetWorkspace = () => {
    setActiveWaypointId(null);
    resetWaypointHistory([]);
    resetTimelineHistory(getDefaultTimeline());
    timelineDirRef.current = null;
    setRouteSegments([]);
    setRoutePoints([]);
    setMetadata({
      ...DefaultMetadata,
      created_at: new Date().toISOString(),
    });
    setSettings(DefaultSettings);
    const mine = ++resetCountRef.current;
    void newProjectLook().then((cards) => {
      if (mine === resetCountRef.current) setSettings((prev) => (prev.hud?.cards ? prev : { ...prev, hud: { ...prev.hud, cards } }));
    });
    setRoutingCache({});
    setProjectThumbnail(null);
    setVersions([]);
    setIsDirty(false);
    setSavedAt(null);
  };

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (isRendering) return;
      const activeEl = document.activeElement;
      const isTyping =
        activeEl?.tagName === "INPUT" ||
        activeEl?.tagName === "TEXTAREA" ||
        activeEl?.getAttribute("contenteditable") === "true";

      if (isTyping || fullScreen.on) return;

      const action = historyKey(e);
      if (!action) return;
      e.preventDefault();
      if (action === "undo") editorMode === "map" ? undoMap() : undoTimeline();
      else editorMode === "map" ? redoMap() : redoTimeline();
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [editorMode, undoMap, redoMap, undoTimeline, redoTimeline, isRendering]);

  const autoLoadTimeline = async (projectDir: string) => {
    const previous = timelineDirRef.current === projectDir ? timelineRef.current : undefined;
    timelineDirRef.current = projectDir;
    refreshMedia();
    let loaded: TimelineData;
    try {
      const read = await loadTimelineData(projectDir, previous);
      loaded = read.timeline;
      if (read.old) beforeAudio.current = { dir: projectDir, timeline: read.old };
    } catch (error) {
      console.error("Failed to load timeline:", error);
      loaded = getDefaultTimeline();
      // The damaged file is kept aside: the next save writes over it.
      const file = await join(projectDir, "timeline.json");
      const kept = await copyFile(file, `${file}.bak`).then(() => true, (e) => {
        console.error("Could not back up timeline.json:", e);
        return false;
      });
      showToast(kept ? t`Could not read the saved timeline. A copy was kept as timeline.json.bak.` : t`Could not read the saved timeline.`, "error");
    }
    resetTimelineHistory(loaded);
    return loaded;
  };

  const metadataRef = useRef(metadata);
  metadataRef.current = metadata;
  /** The parts of a draft put into the open timeline: no undo step, and nothing when another project is open by now. */
  const mergeBackground = useCallback(async (projectDir: string, parts: unknown[]) => {
    const draft = await timelineFromDraft(projectDir, parts);
    await pointerReleased();
    if (metadataRef.current.directory_path !== projectDir) return;
    timelineDirRef.current = projectDir;
    const merged = mergeDraft(timelineRef.current, draft);
    if (merged === timelineRef.current) return merged;
    amendTimeline((t) => mergeDraft(t, draft));
    setIsDirty(true);
    return merged;
  }, [amendTimeline, setIsDirty]);
  const adoptRenderedOverview = useCallback(async (projectDir: string) => {
    const rendered = await readRenderedOverviewNarration(projectDir);
    if (!rendered || !shouldAdoptOverview(rendered, metadataRef.current, projectDir)) return;
    setMetadata((prev) => ({ ...prev, ...rendered }));
    setIsDirty(true);
  }, [setIsDirty]);

  return (
    <WorkspaceContext.Provider
      value={{
        waypoints,
        setWaypoints,
        undoMap,
        redoMap,
        canUndoMap,
        canRedoMap,
        timeline,
        setTimeline,
        autoLoadTimeline,
        mergeBackground,
        adoptRenderedOverview,
        undoTimeline,
        redoTimeline,
        canUndoTimeline,
        canRedoTimeline,
        updateWaypoint,
        routeSegments,
        setRouteSegments,
        activeWaypointId,
        setActiveWaypointId,
        addToSub,
        setAddToSub,
        routePoints,
        setRoutePoints,
        metadata,
        setMetadata,
        updateMetadata,
        settings,
        setSettings,
        updateSettings,
        saveProject,
        loadProject,
        isDirty,
        savedAt,
        dirtyRevision,
        setIsDirty,
        recentProjects,
        setRecentProjects,
        projectThumbnail,
        setProjectThumbnail,
        registerThumbnailGetter,
        resetWorkspace,
        routingCache,
        setRoutingCache,
        versions,
        refreshVersions,
        createVersion,
        restoreVersion,
        deleteVersion: removeVersion,
        isProjectLoading,
      }}
    >
      {children}

      <UnsavedChanges
        isOpen={isUnsavedModalOpen}
        projectName={metadata.project_name || "Untitled Project"}
        onCancel={() => {
          setIsUnsavedModalOpen(false);
          setUnsavedAction(null);
        }}
        onDiscard={() => {
          setIsUnsavedModalOpen(false);
          if (unsavedAction) unsavedAction();
          setUnsavedAction(null);
        }}
        onSave={async () => {
          try {
            await saveProject();
          } catch (e) {
            // Stay on the dialog: continuing (closing, opening another project) after a failed save would lose the work.
            showToast(String(e instanceof Error ? e.message : e), "error");
            return;
          }
          setIsUnsavedModalOpen(false);
          if (unsavedAction) unsavedAction();
          setUnsavedAction(null);
        }}
      />
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context)
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  return context;
}
