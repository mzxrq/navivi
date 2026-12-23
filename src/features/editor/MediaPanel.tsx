import { useCallback, useEffect, useState } from "react";
import { open as dialogOpen } from "@tauri-apps/plugin-dialog";
import { exists, readDir } from "@tauri-apps/plugin-fs";
import { convertFileSrc } from "@tauri-apps/api/core";
import { t } from "@lingui/core/macro";
import { Loader2, Music, Pause, Play, Plus, Replace } from "../../components/ui/icons";
import { Tip } from "../../components/ui/Tip";
import { useUI } from "../../hooks/useUI";
import { call } from "../../services/backend";
import { probeDuration } from "../../services/fileSystem";
import { isPhoto, PHOTO_EXTENSIONS, preparePhotos } from "../../services/imageImport";
import { callSidecar } from "../../services/sidecar";
import { ClipStill } from "./ClipStill";
import type { Footage } from "./model";

export const MEDIA_DRAG = "application/x-navivi-media";
// Its own type, so only the music track takes it.
export const AUDIO_DRAG = "application/x-navivi-audio";
export const MUSIC_DIR = "assets/audio/music";

const VIDEO_EXT = ["mp4", "mov", "mkv", "webm", "m4v"];
const AUDIO_EXT = ["mp3", "wav", "m4a", "aac", "ogg", "flac"];
const hasExt = (list: string[]) => (name: string) => list.includes(name.split(".").pop()!.toLowerCase());
const isVideo = hasExt(VIDEO_EXT);
const isAudio = hasExt(AUDIO_EXT);
const PHOTO_SECONDS = 10;
// Under video/user: the one video folder "Export for sharing" keeps.
const FOOTAGE_DIR = "assets/video/user/timeline";

// Project folders listed, by section. Not recursive: the subfolders hold the pipeline's working files.
const SECTIONS = {
  videos: { dirs: [FOOTAGE_DIR, "assets/video/user", "assets/video/custom"], keep: isVideo },
  photos: { dirs: ["assets/image"], keep: isPhoto },
  waypoints: { dirs: ["assets/video", "assets/video/route", "assets/video/attraction"], keep: (name: string) => /\.mp4$/i.test(name) && !name.startsWith("raw_") },
  audio: { dirs: [MUSIC_DIR, "assets/audio"], keep: isAudio },
};
type Section = keyof typeof SECTIONS;

const baseName = (p: string) => p.split(/[\\/]/).pop() ?? p;
const stem = (p: string) => baseName(p).replace(/\.[^.]+$/, "");

/** The media file as footage for the timeline; a photo is first made into a 10 s clip beside the user's videos. */
export async function footageFrom(dir: string, rel: string): Promise<Footage> {
  let file = rel;
  if (isPhoto(rel)) {
    const src = `${dir}/${rel}`;
    const reply = await callSidecar<{ images: Record<string, string>; failed: Record<string, string> }>("convert_images", {
      paths: [src],
      out_dir: `${dir}/${FOOTAGE_DIR}`,
      clip_seconds: PHOTO_SECONDS,
    });
    if (!reply.success) throw new Error(reply.error);
    if (!reply.images[src]) throw new Error(reply.failed[src]);
    file = `${FOOTAGE_DIR}/${baseName(reply.images[src])}`;
  } else if (!rel.startsWith(`${FOOTAGE_DIR}/`)) {
    // A copy: a render rewrites or renames the clips it made.
    const copied = await call("copy_asset_file", { sourcePath: `${dir}/${rel}`, targetDir: `${dir}/${FOOTAGE_DIR}` });
    file = `${FOOTAGE_DIR}/${baseName(copied)}`;
  }
  const duration = await probeDuration(convertFileSrc(`${dir}/${file}`), "video", 0);
  if (!(duration > 0)) throw new Error(t`This video cannot be read.`);
  return { rel: file, duration, name: stem(rel) };
}

async function listSection(dir: string, section: Section): Promise<string[]> {
  const { dirs, keep } = SECTIONS[section];
  const found: string[] = [];
  for (const sub of dirs) {
    if (!(await exists(`${dir}/${sub}`))) continue;
    for (const e of await readDir(`${dir}/${sub}`)) {
      if (e.isFile && !e.name.startsWith(".") && keep(e.name)) found.push(`${sub}/${e.name}`);
    }
  }
  return found.sort();
}

interface Props {
  dir: string;
  /** Changes when the timeline does, so new files (a render, a converted photo) show up. */
  refreshKey: unknown;
  canReplace: boolean;
  busy: boolean;
  onAdd: (rel: string) => void;
  onReplace: (rel: string) => void;
  onMusic: (rel: string) => void;
  onSound: (rel: string) => void;
}

const itemButton =
  "group/tool relative flex items-center justify-center w-6 h-6 rounded-md bg-black/60 text-white hover:bg-navi focus-visible:opacity-100 opacity-0 group-hover/item:opacity-100 disabled:hidden transition";

const rowButton =
  "group/tool relative flex items-center justify-center w-6 h-6 shrink-0 rounded-md text-zinc-500 dark:text-zinc-400 hover:bg-navi hover:text-white transition-colors";

function startFileDrag(e: React.DragEvent, type: string, rel: string) {
  e.dataTransfer.setData(type, rel);
  e.dataTransfer.effectAllowed = "copy";
  // The browser's own snapshot would take in the buttons' invisible tooltips, and the file below with them.
  const chip = document.createElement("div");
  chip.textContent = stem(rel);
  chip.className = "fixed -top-96 left-0 max-w-56 truncate px-2 py-1 rounded-md bg-navi text-white text-[11px] font-medium";
  document.body.appendChild(chip);
  e.dataTransfer.setDragImage(chip, 12, 12);
  requestAnimationFrame(() => chip.remove());
}

/** One audio file: listen to it here, or make it the video's music (the button, or drag it to the music track). */
function AudioRow({ dir, rel, playing, onPlay, onMusic, onSound }: { dir: string; rel: string; playing: boolean; onPlay: () => void; onMusic: () => void; onSound: () => void }) {
  const listen = playing ? t`Pause` : t`Play`;
  return (
    <div
      draggable
      onDragStart={(e) => startFileDrag(e, AUDIO_DRAG, rel)}
      title={baseName(rel)}
      className="flex items-center gap-1 h-8 px-1 rounded-md cursor-grab active:cursor-grabbing hover:bg-zinc-100 dark:hover:bg-white/5"
    >
      <button type="button" aria-label={listen} onClick={onPlay} className={rowButton}>
        {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
        <Tip label={listen} align="start" />
      </button>
      <span className="flex-1 min-w-0 truncate text-[11px] text-zinc-600 dark:text-zinc-300">{stem(rel)}</span>
      <button type="button" aria-label={t`Add at the playhead`} onClick={onSound} className={rowButton}>
        <Plus className="w-3.5 h-3.5" />
        <Tip label={t`Add at the playhead`} align="end" />
      </button>
      <button type="button" aria-label={t`Use as music`} onClick={onMusic} className={rowButton}>
        <Music className="w-3.5 h-3.5" />
        <Tip label={t`Use as music`} align="end" />
      </button>
      {playing && <audio src={convertFileSrc(`${dir}/${rel}`)} autoPlay onEnded={onPlay} />}
    </div>
  );
}

export function MediaPanel({ dir, refreshKey, canReplace, busy, onAdd, onReplace, onMusic, onSound }: Props) {
  const { showToast } = useUI();
  const [media, setMedia] = useState<Record<Section, string[]>>({ videos: [], photos: [], waypoints: [], audio: [] });
  const [imported, setImported] = useState(0);
  const [playing, setPlaying] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    void Promise.all([listSection(dir, "videos"), listSection(dir, "photos"), listSection(dir, "waypoints"), listSection(dir, "audio")])
      .then(([videos, photos, waypoints, audio]) => {
        if (!stale) setMedia({ videos, photos, waypoints, audio });
      })
      .catch((e) => console.error("Media panel:", e));
    return () => {
      stale = true;
    };
  }, [dir, refreshKey, imported]);

  const importFiles = useCallback(async () => {
    try {
      const picked = await dialogOpen({ multiple: true, filters: [{ name: t`Videos, photos and audio`, extensions: [...VIDEO_EXT, ...PHOTO_EXTENSIONS, ...AUDIO_EXT] }] });
      if (!picked) return;
      const files = Array.isArray(picked) ? picked : [picked];
      const videos = files.filter(isVideo);
      const photos = await preparePhotos(files.filter(isPhoto));
      for (const sourcePath of videos) await call("copy_asset_file", { sourcePath, targetDir: `${dir}/${FOOTAGE_DIR}` });
      for (const sourcePath of files.filter(isAudio)) await call("copy_asset_file", { sourcePath, targetDir: `${dir}/${MUSIC_DIR}` });
      for (const sourcePath of photos.paths) await call("copy_asset_file", { sourcePath, targetDir: `${dir}/assets/image` });
      if (photos.failed.length) showToast(t`Could not import: ${photos.failed.map(baseName).join(", ")}`, "error");
    } catch (e: any) {
      showToast(t`Could not import: ${e?.message ?? e}`, "error");
    }
    setImported((n) => n + 1);
  }, [dir, showToast]);

  const titles: Record<Section, string> = { videos: t`Your videos`, photos: t`Photos`, waypoints: t`Waypoint clips`, audio: t`Audio` };

  return (
    <aside className="relative w-56 shrink-0 flex flex-col min-h-0 border-r border-zinc-200 dark:border-white/5">
      <div className="flex items-center justify-between h-10 pl-3 pr-2 shrink-0">
        <span className="text-[12px] font-semibold text-zinc-700 dark:text-zinc-200">{t`Media`}</span>
        <button type="button" onClick={() => void importFiles()} className="flex items-center gap-1 h-7 px-2 rounded-md text-[12px] font-medium text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors">
          <Plus className="w-3.5 h-3.5" /> {t`Import`}
        </button>
      </div>
      <div className="flex-1 overflow-y-auto px-2 pb-3 space-y-4">
        <p className="px-1 text-[11px] leading-snug text-zinc-400">{t`Drag onto a clip to replace its picture, or between clips to add it.`}</p>
        {(Object.keys(SECTIONS) as Section[])
          .filter((section) => media[section].length)
          .map((section) => (
            <details key={section} open>
              <summary className="px-1 py-1 rounded-md cursor-pointer select-none text-[11px] font-medium text-zinc-500 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-white/5">
                {titles[section]} <span className="text-zinc-400 dark:text-zinc-500">({media[section].length})</span>
              </summary>
              <div className={section === "audio" ? "pt-1" : "grid grid-cols-2 gap-1.5 pt-1"}>
                {media[section].map((rel) => {
                  if (section === "audio")
                    return <AudioRow key={rel} dir={dir} rel={rel} playing={playing === rel} onPlay={() => setPlaying(playing === rel ? null : rel)} onMusic={() => onMusic(rel)} onSound={() => onSound(rel)} />;
                  const src = convertFileSrc(`${dir}/${rel}`);
                  return (
                    <div
                      key={rel}
                      draggable
                      onDragStart={(e) => startFileDrag(e, MEDIA_DRAG, rel)}
                      title={baseName(rel)}
                      className="group/item cursor-grab active:cursor-grabbing"
                    >
                      <div className="relative aspect-video rounded-md overflow-hidden bg-zinc-200 dark:bg-zinc-800 ring-1 ring-black/10 dark:ring-white/10">
                        {isPhoto(rel) ? (
                          <img src={src} alt="" loading="lazy" draggable={false} className="absolute inset-0 w-full h-full object-cover" />
                        ) : (
                          <ClipStill url={src} at={0.5} className="absolute inset-0 w-full h-full object-cover pointer-events-none" />
                        )}
                        <div className="absolute top-1 right-1 flex gap-1">
                          <button type="button" disabled={busy} aria-label={t`Add to the timeline`} onClick={() => onAdd(rel)} className={itemButton}>
                            <Plus className="w-3.5 h-3.5" />
                            <Tip label={t`Add to the timeline`} align="end" />
                          </button>
                          <button type="button" disabled={busy || !canReplace} aria-label={t`Replace the selected clip`} onClick={() => onReplace(rel)} className={itemButton}>
                            <Replace className="w-3.5 h-3.5" />
                            <Tip label={t`Replace the selected clip`} align="end" />
                          </button>
                        </div>
                      </div>
                      <div className="pt-0.5 text-[10px] truncate text-zinc-500 dark:text-zinc-400">{stem(rel)}</div>
                    </div>
                  );
                })}
              </div>
            </details>
          ))}
      </div>
      {busy && (
        <div role="status" className="absolute inset-x-2 bottom-2 flex items-center gap-2 h-8 px-2.5 rounded-lg bg-zinc-900/90 text-white text-[11px] font-medium">
          <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" /> {t`Adding the clip...`}
        </div>
      )}
    </aside>
  );
}
