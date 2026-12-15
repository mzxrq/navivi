/** The workspace's rules as plain functions; `hooks/useWorkspace.tsx` owns the state they work on. */
import type { ProjectMetadata, ProjectSettings, RecentProjects, Waypoint } from "../types";
import { savedImages } from "./waypointImages";

const MAX_RECENTS = 50;
const AI_SETTING_KEYS = ["ai_features_enabled", "ai_provider", "ai_model", "ai_narration_style", "ai_online_models", "ai_online_base_url", "ai_online_send_photos"] as const;

export function pickAiSettings(source: Partial<ProjectSettings>): Partial<ProjectSettings> {
  const picked: Record<string, unknown> = {};
  for (const key of AI_SETTING_KEYS) if (source[key] !== undefined) picked[key] = source[key];
  return picked as Partial<ProjectSettings>;
}

/** The saved AI choices over what is in memory; a change made before they were read wins over both. */
export function mergeSavedAi(
  current: Partial<ProjectSettings>,
  saved: Partial<ProjectSettings> | null | undefined,
  early: Partial<ProjectSettings>,
): Partial<ProjectSettings> {
  return { ...current, ...pickAiSettings(saved ?? {}), ...early };
}

/** The listed recents first, then the database's and the ones found on disk that are not there yet. */
export function mergeRecents(
  listed: RecentProjects[],
  recents: RecentProjects[],
  discovered: RecentProjects[] | null | undefined,
): RecentProjects[] {
  const seen = new Set([...recents, ...listed].map((p) => p.path));
  return [
    ...listed,
    ...recents.filter((r) => !listed.some((p) => p.path === r.path)),
    ...(discovered || []).filter((d) => !seen.has(d.path)),
  ].slice(0, MAX_RECENTS);
}

export function addRecent(listed: RecentProjects[], entry: RecentProjects): RecentProjects[] {
  return [entry, ...listed.filter((p) => p.path !== entry.path)].slice(0, MAX_RECENTS);
}

export function withSaved(
  metadata: ProjectMetadata,
  result: { projName: string; projectDir: string; projId: string; thumbnailPath?: string | null },
): ProjectMetadata {
  return {
    ...metadata,
    project_name: result.projName,
    status: "saved",
    directory_path: result.projectDir,
    project_id: result.projId,
    thumbnail_path: result.thumbnailPath || "",
  };
}

export function metadataFromProject(data: any, defaultName: string): ProjectMetadata {
  return {
    project_id: data.project_id,
    project_name: data.project_name || defaultName,
    user_id: data.user_id,
    created_at: data.created_at,
    status: "saved",
    directory_path: data.directory_path || "",
    thumbnail_path: data.thumbnail_path || "",
    overview_narration: data.overview_narration || "",
    overview_narration_is_auto: data.overview_narration_is_auto === true,
    overview_narration_source_ids: data.overview_narration_source_ids,
    video_title: data.video_title || "",
    video_subtitle: data.video_subtitle || "",
    enable_intro: data.enable_intro ?? true,
  };
}

/** job_config's stops (main, then sub course) as the editor's. A field not listed here is not kept. */
// Every key waypointsFromProject reads or saveProjectData writes; any other key of a saved stop is kept in `extra`.
const KNOWN_WAYPOINT_KEYS = new Set([
  "course", "branchOf", "id", "lat", "lng", "label", "name", "routeMode", "customRoute", "customRouteEle", "drawStyle",
  "customRouteCurve", "lineColor", "viaPoints", "curveOffset", "timestamp", "customMarker", "isStopBy", "connectToRoute",
  "isStreetView", "inaccessible", "permitNote", "skipAssetGeneration", "lockNarrationAudio", "pauseAtWaypoint", "images",
  "popup_image", "videos", "videoSound", "imagePans", "camera_pans", "imageAi", "imageCredits", "image_display",
  "overviewHighlight", "narration", "arrivingNarration", "attractionNarration", "outroDescription", "audioUrl", "videoUrl",
  "legAscentM", "legAscentKey",
]);

const extraFields = (wp: any) => {
  const extra = Object.fromEntries(Object.entries(wp).filter(([key]) => !KNOWN_WAYPOINT_KEYS.has(key)));
  return Object.keys(extra).length ? extra : undefined;
};

export function waypointsFromProject(data: any): Waypoint[] {
  const sub = (data.sub_course?.waypoints ?? []).map((wp: any) => ({ ...wp, course: "sub" }));
  return [...data.waypoints, ...sub].map((wp: any) => ({
    course: wp.course,
    branchOf: wp.branchOf || undefined,
    id: wp.id || crypto.randomUUID(),
    lat: wp.lat,
    lng: wp.lng,
    name: wp.label || wp.name,
    routeMode: wp.routeMode || "walking",
    customRoute: wp.customRoute || [],
    customRouteEle: wp.customRouteEle?.length ? wp.customRouteEle : undefined,
    drawStyle: wp.drawStyle || "linear",
    customRouteCurve: wp.customRouteCurve?.length ? wp.customRouteCurve : undefined,
    lineColor: wp.lineColor || undefined,
    viaPoints: wp.viaPoints?.length ? wp.viaPoints : undefined,
    curveOffset: wp.curveOffset ?? undefined,
    timestamp: wp.timestamp || undefined,
    customMarker: wp.customMarker,

    isStopBy: wp.isStopBy || false,
    connectToRoute: wp.connectToRoute || false,
    isStreetView: wp.isStreetView || undefined,
    inaccessible: wp.inaccessible || undefined,
    permitNote: wp.permitNote || undefined,
    skipAssetGeneration: wp.skipAssetGeneration ?? undefined,
    lockNarrationAudio: wp.lockNarrationAudio ?? undefined,
    pauseAtWaypoint: wp.pauseAtWaypoint ?? undefined,
    images: savedImages(wp),
    videos: wp.videos || [],
    videoSound: wp.videoSound || [],
    imagePans: wp.imagePans || wp.camera_pans || [],
    imageAi: wp.imageAi || [],
    imageCredits: wp.imageCredits || undefined,
    imageDisplay: wp.image_display || "pip",
    overviewHighlight: typeof wp.overviewHighlight === "boolean" ? wp.overviewHighlight : undefined,
    narration: wp.narration || "",
    arrivingNarration: wp.arrivingNarration || "",
    attractionNarration: wp.attractionNarration || "",
    outroDescription: wp.outroDescription || undefined,
    audioUrl: wp.audioUrl,
    videoUrl: wp.videoUrl,
    extra: extraFields(wp),
  }));
}

/** A script the user wrote stays; an empty or automatic one takes what the render spoke. */
export function shouldAdoptOverview(
  rendered: Partial<ProjectMetadata> | null | undefined,
  now: ProjectMetadata,
  projectDir: string,
): boolean {
  const own = (now.overview_narration || "").trim() && now.overview_narration_is_auto !== true;
  return Boolean(rendered && now.directory_path === projectDir && !own && now.overview_narration !== rendered.overview_narration);
}

export function historyKey(e: { key: string; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }): "undo" | "redo" | null {
  if (!(e.metaKey || e.ctrlKey)) return null;
  const key = e.key.toLowerCase();
  if (key === "z") return e.shiftKey ? "redo" : "undo";
  return key === "y" ? "redo" : null;
}
