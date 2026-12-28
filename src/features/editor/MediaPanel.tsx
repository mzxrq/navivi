import { type ReactNode, useCallback, useEffect, useState } from "react";
import { open as dialogOpen } from "@tauri-apps/plugin-dialog";
import { exists, readDir } from "@tauri-apps/plugin-fs";
import { convertFileSrc } from "@tauri-apps/api/core";
import { t } from "@lingui/core/macro";
import { Check, ImageIcon, Loader2, Music, Pause, Play, Plus, Replace, Square, Subtitles, Type, Video } from "../../components/ui/icons";
import { accentPill, focusRing, mutedText, raisedPill } from "../../components/ui/frame";
import { Tip } from "../../components/ui/Tip";
import { useUI } from "../../hooks/useUI";
import { call } from "../../services/backend";
import { hasSound, probeDuration } from "../../services/fileSystem";
import { isPhoto, PHOTO_EXTENSIONS, preparePhotos } from "../../services/imageImport";
import { callSidecar } from "../../services/sidecar";
import { ClipStill } from "./ClipStill";
import type { Footage } from "./model";
import { FOOTAGE_DIR, isUsed, MUSIC_DIR } from "./usedFiles";

export const MEDIA_DRAG = "application/x-navivi-media";
// Its own type, so only the music track takes it.
export const AUDIO_DRAG = "application/x-navivi-audio";

const VIDEO_EXT = ["mp4", "mov", "mkv", "webm", "m4v"];
const AUDIO_EXT = ["mp3", "wav", "m4a", "aac", "ogg", "flac"];
const hasExt = (list: string[]) => (name: string) => list.includes(name.split(".").pop()!.toLowerCase());
const isVideo = hasExt(VIDEO_EXT);
const isAudio = hasExt(AUDIO_EXT);
const PHOTO_SECONDS = 10;

// Project folders listed, by tab. Not recursive: the subfolders hold the pipeline's working files.
const isClip = (name: string) => /\.mp4$/i.test(name) && !name.startsWith("raw_");
const FOLDERS = {
  photos: [{ dirs: ["assets/image"], keep: isPhoto }],
  videos: [
    { dirs: [FOOTAGE_DIR, "assets/video/user", "assets/video/custom"], keep: isVideo },
    { dirs: ["assets/video", "assets/video/route", "assets/video/attraction"], keep: isClip },
  ],
  audio: [{ dirs: [MUSIC_DIR, "assets/audio"], keep: isAudio }],
};
type Files = keyof typeof FOLDERS;
const TABS = ["photos", "videos", "audio", "text"] as const;
type Tab = (typeof TABS)[number];

const TAB_KEY = "navivi_add_tab";
const lastTab = () => TABS.find((x) => x === localStorage.getItem(TAB_KEY)) ?? "photos";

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
  const url = convertFileSrc(`${dir}/${file}`);
  const duration = await probeDuration(url, "video", 0);
  if (!(duration > 0)) throw new Error(t`This video cannot be read.`);
  return { rel: file, duration, name: stem(rel), sound: await hasSound(url) };
}

async function listFolders(dir: string, { dirs, keep }: { dirs: string[]; keep: (name: string) => boolean }): Promise<string[]> {
  const found: string[] = [];
  for (const sub of dirs) {
    if (!(await exists(`${dir}/${sub}`))) continue;
    for (const e of await readDir(`${dir}/${sub}`)) {
      if (e.isFile && !e.name.startsWith(".") && keep(e.name)) found.push(`${sub}/${e.name}`);
    }
  }
  return found.sort();
}

const listTab = async (dir: string, tab: Files) => (await Promise.all(FOLDERS[tab].map((f) => listFolders(dir, f)))).flat();

interface Props {
  dir: string;
  /** From usedFiles. */
  used: Set<string>;
  /** No clip yet, so nothing to put a text on. */
  empty: boolean;
  /** Changes when the timeline does, so new files (a render, a converted photo) show up. */
  refreshKey: unknown;
  canReplace: boolean;
  busy: boolean;
  onAdd: (rel: string) => void;
  onReplace: (rel: string) => void;
  onMusic: (rel: string) => void;
  onSound: (rel: string) => void;
  onTitle: () => void;
  onSubtitles: (e: React.MouseEvent) => void;
  onBanner: () => void;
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
function AudioRow({ dir, rel, used, playing, onPlay, onMusic, onSound }: { dir: string; rel: string; used: boolean; playing: boolean; onPlay: () => void; onMusic: () => void; onSound: () => void }) {
  const listen = playing ? t`Pause` : t`Play`;
  return (
    <div
      draggable
      data-file={rel}
      onDragStart={(e) => startFileDrag(e, AUDIO_DRAG, rel)}
      title={baseName(rel)}
      className="flex items-center gap-1 h-9 px-1 rounded-lg cursor-grab active:cursor-grabbing hover:bg-raised"
    >
      <button type="button" aria-label={listen} onClick={onPlay} className={rowButton}>
        {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
        <Tip label={listen} align="start" />
      </button>
      {used && <Check data-used className={`w-3.5 h-3.5 shrink-0 ${mutedText}`} />}
      <span className={`flex-1 min-w-0 truncate text-[12px] ${used ? mutedText : "font-medium text-zinc-800 dark:text-zinc-100"}`}>{stem(rel)}</span>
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

function MediaCard({ dir, rel, used, busy, canReplace, onAdd, onReplace }: { rel: string; used: boolean } & Pick<Props, "dir" | "busy" | "canReplace" | "onAdd" | "onReplace">) {
  const src = convertFileSrc(`${dir}/${rel}`);
  const picture = `absolute inset-0 w-full h-full object-cover ${used ? "opacity-40 grayscale" : ""}`;
  return (
    <div draggable data-file={rel} onDragStart={(e) => startFileDrag(e, MEDIA_DRAG, rel)} title={baseName(rel)} className="group/item min-w-0 cursor-grab active:cursor-grabbing">
      <div className="relative aspect-video rounded-lg overflow-hidden bg-raised ring-1 ring-black/10 dark:ring-white/10">
        {isPhoto(rel) ? <img src={src} alt="" loading="lazy" draggable={false} className={picture} /> : <ClipStill url={src} at={0.5} className={`${picture} pointer-events-none`} />}
        {used && (
          <span data-used className="absolute top-1 left-1 flex size-5 items-center justify-center rounded-full bg-zinc-900 text-white">
            <Check className="w-3 h-3" />
          </span>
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
      <div className={`pt-1 text-[11px] truncate ${used ? mutedText : "font-medium text-zinc-800 dark:text-zinc-100"}`}>{stem(rel)}</div>
    </div>
  );
}

function FileGroup({ name, count, grid, children }: { name: string; count: number; grid: boolean; children: ReactNode }) {
  return (
    <section aria-label={name}>
      <h4 className="flex items-center justify-between pb-2 text-[12px] font-semibold text-zinc-800 dark:text-zinc-100">
        {name} <span className={`font-medium tabular-nums ${mutedText}`}>{count}</span>
      </h4>
      <div className={grid ? "grid grid-cols-2 gap-2" : ""}>{children}</div>
    </section>
  );
}

export function MediaPanel({ dir, refreshKey, used, empty, canReplace, busy, onAdd, onReplace, onMusic, onSound, onTitle, onSubtitles, onBanner }: Props) {
  const { showToast } = useUI();
  const [tab, setTab] = useState<Tab>(lastTab);
  const [media, setMedia] = useState<Record<Files, string[]>>({ photos: [], videos: [], audio: [] });
  const [imported, setImported] = useState(0);
  const [playing, setPlaying] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    void Promise.all([listTab(dir, "photos"), listTab(dir, "videos"), listTab(dir, "audio")])
      .then(([photos, videos, audio]) => {
        if (!stale) setMedia({ photos, videos, audio });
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

  const show = (next: Tab) => {
    setTab(next);
    localStorage.setItem(TAB_KEY, next);
  };
  const onTabKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const by = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!by) return;
    e.preventDefault();
    e.stopPropagation(); // the arrows also move the playhead
    const next = (TABS.indexOf(tab) + by + TABS.length) % TABS.length;
    show(TABS[next]);
    e.currentTarget.querySelectorAll<HTMLElement>("[role=tab]")[next].focus();
  };
  const tabs = {
    photos: { name: t`Photos`, icon: ImageIcon },
    videos: { name: t`Videos`, icon: Video },
    audio: { name: t`Audio`, icon: Music },
    text: { name: t`Text`, icon: Type },
  };
  const texts = [
    { name: t`Title`, icon: Type, run: onTitle },
    { name: t`Subtitles`, icon: Subtitles, run: onSubtitles },
    { name: t`Banner`, icon: Square, run: onBanner },
  ];

  const files = tab === "text" ? [] : media[tab];
  const groups = [
    { name: t`Not used yet`, inVideo: false, list: files.filter((f) => !isUsed(f, used)) },
    { name: t`In the video`, inVideo: true, list: files.filter((f) => isUsed(f, used)) },
  ].filter((g) => !g.inVideo || g.list.length);

  return (
    <aside className="relative w-56 xl:w-[264px] shrink-0 flex flex-col gap-4 min-h-0 overflow-hidden rounded-[20px] bg-panel p-4 short:gap-2.5 short:py-3">
      <div className="flex items-center justify-between shrink-0">
        <h3 className="text-[15px] font-bold text-zinc-900 dark:text-zinc-100">{t`Add`}</h3>
        <button type="button" onClick={() => void importFiles()} className={`${raisedPill} h-8 px-3 text-[12px]`}>
          <Plus className="w-3.5 h-3.5" /> {t`Import`}
        </button>
      </div>
      <div role="tablist" aria-label={t`Add`} onKeyDown={onTabKey} className="flex shrink-0 gap-1 rounded-full bg-raised p-1">
        {TABS.map((id) => {
          const { name, icon: Icon } = tabs[id];
          const on = id === tab;
          return (
            <button key={id} type="button" role="tab" aria-label={name} aria-selected={on} tabIndex={on ? 0 : -1} onClick={() => show(id)} className={`${on ? `${accentPill} min-w-0 flex-1` : `w-8 xl:w-10 rounded-full hover:bg-panel ${focusRing}`} group/tool relative flex h-9 items-center justify-center gap-1.5 text-[12px] max-xl:gap-1 short:h-8`}>
              <Icon className="w-4 h-4 shrink-0" />
              {on ? <span data-name className="truncate">{name}</span> : <Tip label={name} align={id === "text" ? "end" : undefined} />}
            </button>
          );
        })}
      </div>
      <div className="flex-1 min-h-0 -mr-2 pr-2 overflow-y-auto custom-scrollbar space-y-5">
        {tab === "text" ? (
          <div className="space-y-2">
            {texts.map(({ name, icon: Icon, run }) => (
              <button key={name} type="button" disabled={empty} onClick={run} className={`flex h-11 w-full items-center gap-3 rounded-xl bg-raised px-3 text-[13px] font-medium text-zinc-800 transition hover:brightness-95 disabled:opacity-50 dark:text-zinc-100 dark:hover:brightness-125 ${focusRing}`}>
                <Icon className="w-4 h-4 shrink-0" /> {name}
              </button>
            ))}
          </div>
        ) : (
          <>
            {groups.map(({ name, inVideo, list }) => (
              <FileGroup key={name} name={name} count={list.length} grid={tab !== "audio"}>
                {list.map((rel) =>
                  tab === "audio" ? (
                    <AudioRow key={rel} dir={dir} rel={rel} used={inVideo} playing={playing === rel} onPlay={() => setPlaying(playing === rel ? null : rel)} onMusic={() => onMusic(rel)} onSound={() => onSound(rel)} />
                  ) : (
                    <MediaCard key={rel} {...{ dir, rel, busy, canReplace, onAdd, onReplace }} used={inVideo} />
                  ),
                )}
              </FileGroup>
            ))}
            {tab !== "audio" && <p className={`text-[12px] leading-snug ${mutedText}`}>{t`Drag onto a clip to replace its picture, or between clips to add it.`}</p>}
          </>
        )}
      </div>
      {busy && (
        <div role="status" className="absolute inset-x-3 bottom-3 flex items-center gap-2 h-9 px-3 rounded-lg bg-zinc-900/90 text-white text-[12px] font-medium">
          <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" /> {t`Adding the clip...`}
        </div>
      )}
    </aside>
  );
}
