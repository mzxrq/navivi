import type { Dispatch, SetStateAction, } from "react";
import type { TimelineData } from "../features/editor/model";
import type { AiProviderId, OnlineProvider } from "../services/ai/providers";
import type { PhotoCredit } from "../services/placePhotos";

export type RouteMode = "driving" | "walking" | "direct" | "curve" | "ferry" | "calculating" | "draw";
export type TrackKind = "video" | "overlay" | "subtitle" | "audio";
export type ClipKind = "video" | "audio" | "image" | "text" | "subtitle";

// How a drawn anchor bends the path: null = sharp corner, "auto" = smooth with handles worked out from its neighbours,
// object = smooth with handles the user dragged (offsets in degrees from the anchor, kept in a line).
export type AnchorCurve = "auto" | { in: [number, number]; out: [number, number] } | null;

export interface Waypoint {
  id: string;
  lineColor?: [number, number, number];
  lat: number;
  lng: number;
  name: string;
  customMarker?: string;
  images?: string[];
  imageDisplay?: "pip" | "fullscreen" | "cover"; // pip = boxed card (what the app has always written), cover = photo fills the frame
  overviewHighlight?: boolean; // false = the overview narration skips this stop; unset = described like the rest
  imagePans?: string[];
  // Per photo, with "AI photo clips" off: this one still goes through ComfyUI. Parallel to `images`, like imagePans.
  imageAi?: boolean[];
  imageCredits?: Record<string, PhotoCredit>; // who took a photo that was found online, keyed by the photo's path
  videos?: string[];
  videoSound?: boolean[];
  arrivingNarration?: string;
  attractionNarration?: string;
  outroDescription?: string; // shown on this place's themed outro screen
  isGeneratingAudio?: boolean;
  audioUrl?: string;
  isGeneratingVideo?: boolean;
  videoPrompt?: string;
  videoUrl?: string;
  routeMode: RouteMode;
  legSeconds?: number; // the walk leaving this stop lasts this long (Leg length); unset = follows its narration
  customRoute?: [number, number][];
  customRouteEle?: (number | null)[]; // recorded elevation (m) of [this stop, ...customRoute, next stop]; only valid while its length is customRoute.length + 2
  connectToRoute?: boolean;
  skipAssetGeneration?: boolean;
  lockNarrationAudio?: boolean; // keep this stop's voice take as-is; the pipeline never re-runs TTS for it, even on --force or a script change
  isStub?: boolean;
  pauseAtWaypoint?: boolean;
  generatingScriptType?: "arriving" | "attraction" | null;
  isStopBy?: boolean;
  hideInOutro?: boolean; // scrapbook outro leaves this stop's card out
  noOutroBadge?: boolean; // scrapbook outro card without the pink number circle
  isStreetView?: boolean; // a photo card on the leg that passes it (job_config street_views); also isStopBy, never routed
  inaccessible?: boolean; // "Closed": a stop-by that can't be visited any more; its narration is the reason
  permitNote?: string; // a stop-by that needs a permit: amber pin, and the course overview's warning badge says this
  drawStyle?: "linear" | "spline"; // legacy: a "spline" leg with no customRouteCurve reads as every anchor smooth
  customRouteCurve?: AnchorCurve[]; // parallel to customRoute; ignored when its length differs
  viaPoints?: [number, number][]; // intermediate routing nudge points for the outgoing leg
  curveOffset?: number;
  timelineOffset?: number;
  videoOffset?: number;
  audioOffset?: number;
  timestamp?: string;
  course?: "sub"; // a sub course stop (utils/courses.ts)
  branchOf?: string; // a sub course anchor: the main stop it stands for
  extra?: Record<string, unknown>; // fields of the saved stop this version does not know (a newer one wrote them); saved back as they were
}

export interface RouteSegment {
  positions: [number, number][];
  mode: string;
  /** No router answered: the line is straight between the stops. */
  failed?: boolean;
}

// One text look, shared by the intro title/subtitle and burned captions
// (services/localization/text_style.py). Sizes are px on a 1920x1080 frame;
// colours are CSS hex. Every field is optional; missing ones use the default.
export interface TextStyle {
  font_family?: string;
  font_size?: number; // 8–300
  color?: string; // "#RRGGBB"
  opacity?: number; // 0–1
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  outline_width?: number; // 0–20
  outline_color?: string;
  shadow?: number; // 0–20 (0–60 on a text-track line, where > 1 is a glow)
  shadow_color?: string;
  shadow_feather?: number; // glow softness, % of its reach that is blur rather than solid (0–100, default 50)
  letter_spacing?: number; // -20–50
  // Captions only: box behind the text (the default caption look).
  background?: boolean;
  background_color?: string;
  background_opacity?: number; // 0–1
  background_radius?: number; // corner radius, px on a 1080p frame (0–100)
  // Captions only.
  position?: "bottom" | "middle" | "top";
  margin_v?: number; // px from that edge, 0–400
  max_chars_per_line?: number; // 0 = no limit
}

// start dev 1 settings
export type SummaryCardStyle = "glass" | "taskbar" | "stacked" | "columns";
export type LookMode = "walking" | "driving" | "car" | "ferry" | "airplane";
export type VideoTextLanguage = "auto" | "en" | "ja";

/** The user's own picture over every frame of the export. `file` is relative to the project; `size` is its width in percent of the video's. */
export interface VideoLogo {
  file: string;
  corner: "top-left" | "top-right" | "bottom-left" | "bottom-right";
  size: number;
}

export interface ProjectSettings {
  logo?: VideoLogo;
  scenes?: { use: string }[]; // the video's parts in order (job_config `scenes`); unset = the default list
  layout?: { pages: Partial<Record<"leg" | "stop", { sections: import("../features/page/pageModel").Section[] }>>; sections?: import("../features/page/pageModel").Section[] }; // the page's sections (job_config `layout`); unset = full-frame clips
  hud?: Record<string, unknown>; // the themed look: { theme, layout (card overrides, banners), names, scene } (job_config settings.hud); unset = the classic look
  sub_course_name?: string; // the sub course's title (utils/courses.ts)
  photo_board?: { layers?: Record<string, { in?: string; out?: string; start?: number | null; duration?: number; gap?: number; hidden?: boolean; place?: string }> }; // the Photo board layers (features/editor/photoBoard.ts); unset = today's look
  fps: number;
  line_color: [number, number, number];
  line_thickness: number;
  route_line_border_color?: [number, number, number];
  route_line_border_thickness?: number;
  marker_color: [number, number, number];
  marker_radius?: number; // unset = the renderer default
  routeMarker?: string;
  pause: number;
  summary_hold: number;
  summary_fade: number;
  start_coords?: [number, number];
  /** App-wide, never saved in a project: the workspace merges them in from the `api_keys` app setting (utils/apiKeys.ts). */
  mapbox_api_key?: string;
  ors_api_key?: string;
  mapillary_api_key?: string;
  auto_save_interval: number;
  skip_rich_media?: boolean;
  default_route_mode?: RouteMode;
  route_mode_per_stop?: boolean; // a new stop takes the travel mode of the stop before it
  default_export_resolution?: "4k" | "1440p" | "1080p" | "720p"; // 1080p = the clips' own size
  export_fps?: number; // unset = the project's fps
  export_burn_subtitles?: boolean; // unset = burned in
  export_save_srt?: boolean;
  /** "owner/id" of the Mapbox style the video is drawn on. Unset keeps each step's own (outdoors for legs, streets elsewhere). */
  mapbox_style_id?: string;
  /** The video's map follows the map style picked in the editor, until the person chooses a style in the video settings. Unset: follows unless a style was already chosen. */
  follow_editor_map_style?: boolean;
  /** What the AI writes stop scripts in. Auto (or unset) follows the language of the project's own text, else the app's. */
  narration_language?: "auto" | "ja" | "en";
  mapbox_retina?: boolean; // unset = on
  default_ducking_level?: number;
  subtitle_font?: string; // default Meiryo
  subtitle_font_size?: number; // px on a 1080p frame, default 71
  subtitle_color?: string; // This uses ASS color format, &HAABBGGRR -- alpha,  blue-green-red
  subtitle_outline_color?: string; // the caption box color (libass fills the box with it), same format, &H66000000 by default
  subtitle_bold?: boolean; // false unless necessary
  subtitle_alignment?: number;
  subtitle_margin_v?: number;
  // The subtitle_* fields above are no longer read; captions use caption_style.
  caption_style?: TextStyle;
  intro_title_style?: TextStyle;
  intro_subtitle_style?: TextStyle;
  intro_kicker_style?: TextStyle;
  // Small line above the intro/outro title, e.g. "和歌山県 和歌山市". Undefined = not detected yet.
  intro_location?: string;
  intro_location_manual?: boolean; // typed by the user: stop following the first waypoint
  intro_location_at?: string; // first waypoint "lat,lng" (3 dp) intro_location was detected for
  overview_intro?: string; // course introduction: opens the "course" overview narration, spoken over the intro photos
  overview_style?: "walk" | "course" | "map"; // overview video type; each has its own script (absent = walk)

  // Append "· N か所" to the intro/outro subtitle (default on).
  intro_place_count?: boolean;
  intro_photo_motion?: boolean; // false: the intro's photos are held still (no zoom/pan); videos keep their own motion
  // Intro look: photo slideshow + title (absent), or a silent two-scene, text-led intro.
  intro_style?: "slideshow" | "cinematic" | "documentary";
  intro_lines?: string[]; // [opening, closing] for the text-led styles; empty = written by the script model
  // Look for attraction place names on the text track (editor's "Apply to all").
  place_label_look?: {
    position?: "top" | "middle" | "bottom";
    margin_v?: number;
    align?: "left" | "center" | "right";
    margin_h?: number;
    animation?: "pop" | "fade" | "none";
    title_style?: TextStyle;
    subtitle_style?: TextStyle;
    title_margin_top?: number;
    subtitle_margin_top?: number;
  };
  show_route_heatmap?: boolean;
  street_photos_at_turns?: boolean;
  map_3d?: boolean; // the editor map's 3D terrain switch, remembered per project
  // "Look of the video" (Project settings). Every key is optional: unset = what the renderer always did (videoLookDefaults).
  summary_card_style?: SummaryCardStyle;
  theme?: "light" | "dark"; // the video's HUD and card theme, not the app's
  card_border_color?: [number, number, number];
  card_border_thickness?: number;
  map_font_size?: number;
  show_compass?: boolean;
  waypoint_map_border?: boolean;
  waypoint_intro_freeze?: number;
  show_leg_wide_intro?: boolean;
  res_follow_pitch?: number;
  overview_title?: string;
  overview_max_leg_seconds?: number;
  overview_intro_card_scale?: number;
  overview_intro_clean_hold_seconds?: number;
  overview_recap_hold_seconds?: number; // the totals card stays at least this long after the {distance} cue
  enable_ending_highlight?: boolean;
  overview_cards_stay?: boolean; // "Walk the route": each stop's card stays up once shown (default on)
  enable_outro?: boolean;
  outro_style?: "scroll" | "grid" | "scrapbook";
  outro_route_info?: boolean;
  finale_narration?: string; // spoken over the whole-route finale (98_finale_narration.wav)
  finale_shrink_without_voice?: boolean; // the finale opens on the last stop's photo without narration too; unset = on the last walk's map
  enable_finale?: boolean; // before the outro: the last stop's photo shrinks onto its pin and the camera pulls back to the whole route
  quiet_stop_transition?: "slide" | "zoom"; // between walking legs: slide on from the leg before, or zoom out and in
  outro_content_position?: number; // scrapbook: where the photos sit below the title, 0 = top .. 1 = bottom
  // The outro's title box: height in 1080-line px and fill colour ("#RRGGBB"; unset = the page background),
  // and its text styles (unset = the intro's).
  outro_header_height?: number;
  outro_header_color?: string;
  outro_kicker_style?: TextStyle;
  outro_title_style?: TextStyle;
  outro_subtitle_style?: TextStyle;
  start_pin_color?: [number, number, number];
  end_pin_color?: [number, number, number];
  stopby_pin_color?: [number, number, number];
  arrived_marker_color?: [number, number, number];
  drawn_pin_color?: [number, number, number];
  mode_line_colors?: Partial<Record<LookMode, [number, number, number]>>;
  overview_speed_multiplier?: number;
  res_target_avg_seconds?: number;
  res_max_segment_seconds?: number;
  camera_follow_distance_m?: number;
  bearing_smoothing?: number;
  enable_fullscreen_popups?: boolean;
  hide_route_on_popup?: boolean;
  upscale_popup_images?: boolean;
  ai_model?: string;
  ai_provider?: AiProviderId; // who writes the scripts; unset = the local Ollama model in ai_model
  ai_online_models?: Partial<Record<OnlineProvider, string>>;
  ai_online_base_url?: string; // only the "Other (OpenAI-compatible)" provider asks for one
  ai_online_send_photos?: boolean; // true unless switched off
  /** Language of the text drawn into the video (HUD, cards, intro/outro labels). "auto" (or unset) follows the language the project was saved in. */
  video_text_language?: VideoTextLanguage;
  hardware_spec_override?: "auto" | "high" | "low";
  show_render_terminal?: boolean;
  marked_regeneration_waypoints?: string[];
  ai_features_enabled?: boolean;
  // auto: added by the MeCab scan; pitch: one H/L per mora of the reading, e.g. "LHHH" (from 葛城(かつらぎ:LHHH))
  pronunciation_dictionary?: Array<{ word: string; reading: string; auto?: boolean; pitch?: string }>;
  // engine: irodori | qwen3 | kokoro, or the id of a voice add-on (its own settings in `addon`)
  tts?: { engine?: string; addon?: Record<string, unknown>; voice?: string; kokoro_voice?: string; speed?: number; quality?: "fast" | "balanced" | "best"; caption?: string };
  auto_overview_cues?: boolean;
  // One switch per cue auto_overview_cues places (on when unset).
  auto_cue_n?: boolean;
  auto_cue_go?: boolean;
  auto_cue_start?: boolean;
  auto_cue_extras?: boolean;
  auto_cue_closed?: boolean;
  auto_cue_scene?: boolean;
  auto_narration_cues?: boolean;
  global_pronunciation_dictionary?: Array<{ word: string; reading: string }>;
  auto_dictionary?: boolean; // false: no auto words (useAutoFurigana); on when unset
  enable_attraction_videos?: boolean;
  photo_clip_engine?: "ai" | "cpu"; // "cpu": attraction photo clips are the 3D photo move only, never ComfyUI

  use_narration_cues?: boolean;
}

export interface ProjectMetadata {
  project_id?: string;
  user_id: string;
  project_name: string;
  theme?: string;
  created_at: string;
  status: string;
  directory_path: string;
  archive_path?: string;
  thumbnail_path?: string;
  overview_narration?: string;
  /** False once the user wrote or edited it: the pipeline then never replaces it. */
  overview_narration_is_auto?: boolean;
  /** Which stops an auto script was written for (a string from Python); a different set makes it stale. */
  overview_narration_source_ids?: unknown;
  video_title?: string;
  video_subtitle?: string;
  enable_intro?: boolean;
}
// end dev 1 settings

export interface RecentProjects {
  projectId?: string;
  name: string;
  path: string;
  lastOpened: number;
  thumbnailPath?: string;
}

export type { TimelineData, Segment, SubtitleCue, MusicBed } from "../features/editor/model";

export interface QualityProfile {
  id: string;
  label: string;
  width: number;
  height: number;
  bitrateKbps: number;
  fps: number;
}

export interface ProjectVersion {
  id: string;
  projectId: string;
  projectName: string;
  label: string;
  createdAt: string;
  waypointCount: number;
  clipCount: number;
}

export interface ProjectVersionSnapshot extends ProjectVersion {
  waypoints: Waypoint[];
  routeSegments: RouteSegment[];
  metadata: ProjectMetadata;
  settings: ProjectSettings;
  timeline: TimelineData;
  routePoints: number[][];
  routingCache: Record<string, [number, number][]>;
  activeWaypointId: string | null;
}

// Global State Interface
export interface WorkspaceState {
  isProjectLoading: boolean;
  // Waypoints
  waypoints: Waypoint[];
  setWaypoints: Dispatch<SetStateAction<Waypoint[]>>;
  updateWaypoint: (id: string, data: Partial<Waypoint>) => void;
  undoMap: () => void;
  redoMap: () => void;
  canUndoMap: boolean;
  canRedoMap: boolean;
  // Timeline History (2026-08-26 15:52:49)
  timeline: TimelineData;
  setTimeline: (action: SetStateAction<TimelineData>) => void;
  autoLoadTimeline: (projectDir: string) => Promise<TimelineData>;
  /** A draft's parts put into the timeline while they are being made: no undo step. */
  mergeBackground: (projectDir: string, parts: unknown[]) => Promise<TimelineData | undefined>;
  adoptRenderedOverview: (projectDir: string) => Promise<void>;
  undoTimeline: () => void;
  redoTimeline: () => void;
  canUndoTimeline: boolean;
  canRedoTimeline: boolean;
  // Routing Engine
  routeSegments: RouteSegment[];
  setRouteSegments: Dispatch<SetStateAction<RouteSegment[]>>;
  activeWaypointId: string | null;
  setActiveWaypointId: (id: string | null) => void;
  addToSub: boolean;
  setAddToSub: (on: boolean) => void;
  routePoints: number[][];
  setRoutePoints: Dispatch<SetStateAction<number[][]>>;
  projectThumbnail: string | null;
  setProjectThumbnail: (thumbnail: string | null) => void;
  registerThumbnailGetter: (fn: () => string | null | Promise<string | null>) => void;
  // Project Config
  metadata: ProjectMetadata;
  setMetadata: Dispatch<SetStateAction<ProjectMetadata>>;
  updateMetadata: (data: Partial<ProjectMetadata>) => void;
  settings: ProjectSettings;
  setSettings: Dispatch<SetStateAction<ProjectSettings>>;
  updateSettings: (data: Partial<ProjectSettings>) => void;
  // FileSystem thingy
  saveProject: (overrideName?: string, asDuplicate?: boolean, safeFolderName?: string, recordVersion?: boolean) => Promise<string | undefined>;
  loadProject: (forcePath?: string, isFolder?: boolean) => Promise<boolean>;
  recentProjects: RecentProjects[];
  setRecentProjects: Dispatch<SetStateAction<RecentProjects[]>>;
  isDirty: boolean;
  savedAt: number | null; // when this project was written last; null for one never saved
  dirtyRevision: number;
  setIsDirty: (val: boolean) => void;
  resetWorkspace: () => void;
  routingCache: Record<string, [number, number][]>;
  setRoutingCache: Dispatch<SetStateAction<Record<string, [number, number][]>>>;
  versions: ProjectVersion[];
  refreshVersions: () => Promise<void>;
  createVersion: (label?: string) => Promise<ProjectVersion | null>;
  restoreVersion: (versionId: string) => Promise<boolean>;
  deleteVersion: (versionId: string) => Promise<boolean>;
}


// SQLite rows (src-tauri/src/db). Settings and snapshots are stored as JSON documents.
export type DbErrorCode = "not_found" | "conflict" | "invalid" | "db";

export interface DbError {
  code: DbErrorCode;
  message: string;
}

export interface DbProject {
  id: string;
  userId: string | null;
  name: string;
  theme: string | null;
  status: string;
  directoryPath: string;
  archivePath: string | null;
  thumbnailPath: string | null;
  videoTitle: string;
  videoSubtitle: string;
  enableIntro: boolean;
  overviewNarration: string;
  overviewNarrationIsAuto: boolean;
  overviewNarrationSourceIds: unknown[];
  createdAt: string;
  updatedAt: number;
  lastOpenedAt: number | null;
  deletedAt: number | null;
}

export interface DbProjectInput {
  id: string;
  name: string;
  directoryPath: string;
  userId?: string | null;
  theme?: string | null;
  status?: string;
  archivePath?: string | null;
  thumbnailPath?: string | null;
  videoTitle?: string;
  videoSubtitle?: string;
  enableIntro?: boolean;
  overviewNarration?: string;
  overviewNarrationIsAuto?: boolean;
  overviewNarrationSourceIds?: unknown[];
  createdAt?: string;
}

// Omitted = unchanged; null clears a nullable column.
export type DbProjectPatch = Partial<Omit<DbProjectInput, "id" | "createdAt">>;

export interface DbProjectQuery {
  search?: string;
  includeDeleted?: boolean;
  onlyDeleted?: boolean;
  sort?: "recent" | "name" | "updated" | "created";
  limit?: number;
  offset?: number;
}

export interface DbVersion extends ProjectVersion {
  snapshot: ProjectVersionSnapshot;
}

export interface DbLegacyImport {
  project: DbProjectInput;
  settings?: ProjectSettings | null;
  versions?: DbVersion[];
  routeCache?: Record<string, [number, number][]>;
}

export interface DbImportReport {
  project: DbProject;
  created: boolean;
  settingsImported: boolean;
  versionsImported: number;
  routesImported: number;
}
