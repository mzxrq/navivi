import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { open as dialogOpen, save as dialogSave } from "@tauri-apps/plugin-dialog";
import { readTextFile, writeTextFile } from "@tauri-apps/plugin-fs";
import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../hooks/useWorkspace";
import { useUI } from "../../hooks/useUI";
import { ChevronsRightLeft, ClipboardPaste, Copy, CopyPlus, FileText, Film, Gauge, ImageIcon, Images, Layers, LinkIcon, Maximize, Mic, Music, Plus, RotateCcw, Scissors, Slice, Sparkles, Square, Subtitles, Trash2, Type, UnlinkIcon, Video, Volume2, VolumeX, Undo2, WandSparkles, ZoomIn, ZoomOut } from "../../components/ui/icons";
import { addOverlay, drawOverlay, makeOverlay, patchOverlay, removeOverlay, videoOverlay, type OverlayKind } from "./overlays";
import { type Item } from "../page/pageModel";
import { useCardEdit } from "./CardScopeSwitch";
import { editCard as editedCard } from "./cards";
import type { Overlay } from "./model";
import { keyedOf, patchKeyed, setValue } from "./keyed";
import { useStopRegen } from "../../hooks/useStopRegen";
import { useBackground } from "../../hooks/useBackgroundWork";
import { BackgroundStatus } from "./BackgroundStatus";
import { unmadeLength } from "../../services/background";
import { RegenQueueCard } from "./RegenQueueCard";
import { VoicePiecesDialog, type PiecesSource } from "./VoicePiecesDialog";
import { type ClipFiles, type RegenKind, type RouteClip, clipFiles, fileIsStop, isBusyClip, legIsCurrent, legOf, narrationOf, onlyNarration, routeClipOf, stopIndexOf, voiceFiles } from "../../services/stopRegen";
import { Tip } from "../../components/ui/Tip";
import { openContextMenu, separator, type MenuEntry } from "../../components/ui/menuItems";
import { hasSound, probeDuration, toAbsoluteProjectPath, toRelativeProjectPath } from "../../services/fileSystem";
import { convertFileSrc } from "@tauri-apps/api/core";
import {
  addLayer,
  showTrack,
  anchorCue,
  autoArrange,
  autoTimeBlocks,
  userEdit,
  splitAt,
  cuesFromTimed,
  cuesToSrt,
  type DropTarget,
  type Footage,
  insertFootage,
  isSong,
  isVoice,
  replaceFootage,
  listed,
  restoreFootage,
  layout,
  voiceKey,
  newId,
  parsePlainBlocks,
  parseTimedSrt,
  placeCue,
  placedCues,
  placedSounds,
  type PlacedSound,
  Segment,
  sourceOf,
  speedOf,
  SubtitleCue,
  TextClip,
  TimelineData,
  voiceOf,
} from "./model";
import { addSong, addSound, duplicateClip, duplicateSound, editClip, linkedSounds, linkSound, moveSentence, partsOf, patchSound, removeSentence, removeSound, sentenceSpan, sentencesOn, setCuesLinked, splitSound, unlinkSound, withoutSongs, withVoiceLines } from "./audio";
import { ExportDialog } from "./ExportDialog";
import { laneName } from "./LaneHead";
import { RegenerateDialog } from "./RegenerateDialog";
import { TransitionMenu } from "./TransitionFields";
import { SoundMenu } from "./SoundLevels";
import { showGroup } from "./Groups";
import { MagicCutDialog } from "./MagicCutDialog";
import { hasPauses } from "./magicCut";
import { useClipDelete } from "./DeleteAudioDialog";
import { footageFrom, MediaPanel } from "./MediaPanel";
import { KeyframesPanel } from "./KeyframesPanel";
import { MUSIC_DIR, usedFiles } from "./usedFiles";
import { copied, duplicated, pasted, withoutCopied, type Copied } from "./clipboard";
import { LibraryTrack, MusicPicker } from "./MusicPicker";
import { Inspector, SPEED_FIELD } from "./Inspector";
import { CardsBanner } from "./CardsBanner";
import { useCardRedraw } from "./useCardRedraw";
import { useCleanAudio } from "./cleanAudio";
import { player } from "./player";
import { Preview } from "./Preview";
import { useLiveWalks } from "./live/useLiveWalks";
import { currentWalks } from "./live/livePage";
import { fullScreen, keyAllowedInFullScreen, useFullScreen } from "./fullScreen";
import { VideoSizeBar } from "./VideoSizeBar";
import { fitTimeline, LARGE_TIMELINE, loadTimelineSize, saveTimelineSize, SIZE_BAR_H, TIMELINE_TOOLS_H } from "./videoSize";
import { cueSelection, Lane, Selection, selectedCueIds, timelineHeight, TimelinePane } from "./TimelinePane";
import { call } from "../../services/backend";

// What Copy or Cut took, to paste in the same project.
let clipboard: { dir?: string; item: Copied } | null = null;

const VIDEO_EXT = ["mp4", "mov", "mkv", "webm", "m4v"];
const AUDIO_EXT = ["mp3", "wav", "m4a", "aac", "ogg", "flac"];
const baseName = (p: string) => p.split(/[\\/]/).pop() ?? p;
const stem = (p: string) => baseName(p).replace(/\.[^.]+$/, "");

const toolButton =
  "group/tool relative flex shrink-0 items-center justify-center size-9 rounded-full text-zinc-700 dark:text-zinc-300 hover:bg-raised disabled:opacity-40 disabled:pointer-events-none transition-colors";

export function EditorView() {
  const { timeline, setTimeline, metadata, autoLoadTimeline, waypoints, settings } = useWorkspace();
  const { showToast, isRendering, exportOpen, setExportOpen } = useUI();
  const { busy: regenBusy, waiting: regenWaiting, regenerate, regenerateClip, regenerateLeg, makeLive, stopInfo } = useStopRegen();
  const regenLabel = ({ index, kind }: { index: number | RouteClip; kind: string }) => {
    const what = { voice: t`Voice`, subtitles: t`Subtitles`, photo: t`Photo clip`, video: t`Video`, walk: t`Walking clip`, live: t`Walking clip`, record: t`Walking clip` }[kind] ?? kind;
    const where = typeof index === "number" ? waypoints[index]?.name ?? "" : { intro: t`Intro`, overview: t`Overview`, outro: t`Outro` }[index];
    return `${where} · ${what}`;
  };
  const dir = metadata.directory_path;
  useCardRedraw();
  useCleanAudio(dir, timeline);

  const [draft, setDraft] = useState<TimelineData | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [pps, setPps] = useState(0);
  const [regenerateOpen, setRegenerateOpen] = useState(false);
  const [musicOpen, setMusicOpen] = useState(false);
  const [mediaOpen, setMediaOpen] = useState(true);
  const [placing, setPlacing] = useState(false);
  const [razor, setRazor] = useState(false);
  const [pausesOf, setPausesOf] = useState<{ scope: Selection } | null>(null); // the open Magic cut window
  const [timelineSize, setTimelineSize] = useState(loadTimelineSize); // px; null = automatic
  const [room, setRoom] = useState(Infinity); // the height the video and the lanes share
  const sharedRef = useRef<HTMLDivElement>(null);
  const mediaClosedForVideo = useRef(false);
  // The narration file whose sentences are being picked, and what voices the picked ones again.
  const [piecesFor, setPiecesFor] = useState<{ title: string; sources: PiecesSource[] } | null>(null);
  const view = draft ?? timeline;
  const work = useBackground();
  const walkStates = work.jobs.filter((j) => /^(walk|record):/.test(j.id)).map((j) => j.state + j.key).join();
  const { walks: allWalks } = useLiveWalks(dir, `${timeline.segments.map((s) => s.gen ?? "").join()} ${regenBusy ? "" : "idle"} ${walkStates}`);
  const walks = useMemo(() => currentWalks(allWalks, timeline.segments, waypoints), [allWalks, timeline.segments, waypoints]);
  const makingWalks = [regenBusy, ...regenWaiting].flatMap((job) => job?.leg ?? []);
  const { placed, total } = useMemo(() => layout(view), [view]);

  useEffect(() => {
    if (dir && timeline.segments.length === 0) void autoLoadTimeline(dir);
    return () => player.set({ playing: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dir]);

  useEffect(() => {
    const seen = new ResizeObserver(([entry]) => setRoom(entry.contentRect.height - SIZE_BAR_H - TIMELINE_TOOLS_H));
    if (sharedRef.current) seen.observe(sharedRef.current);
    return () => seen.disconnect();
  }, []);

  // Arrows then move the time, not a banner or a sentence.
  const full = useFullScreen();
  useEffect(() => {
    if (full) setSelection((s) => (s?.type === "overlay" || s?.type === "sound" ? null : s));
  }, [full]);

  const timelineH = fitTimeline(timelineSize, timelineHeight(view), room);
  const resizeTimeline = (size: number | null, done: boolean) => {
    const next = size === null ? null : fitTimeline(size, 0, room);
    setTimelineSize(next);
    if (done) saveTimelineSize(next);
  };
  const large = timelineSize !== null;
  const toggleLarge = () => {
    resizeTimeline(large ? null : LARGE_TIMELINE, true);
    if (large && mediaClosedForVideo.current) setMediaOpen(true);
    mediaClosedForVideo.current = !large && mediaOpen;
    if (!large) setMediaOpen(false);
  };

  useEffect(() => {
    if (!pps && total > 0) setPps(Math.min(80, Math.max(4, (window.innerWidth - 260) / total)));
  }, [pps, total]);

  // Importing awaits a file dialog, a copy and a probe; the timeline to build on is the one at the end, not the one at the click.
  const latestTimeline = useRef(timeline);
  latestTimeline.current = timeline;
  const commit = useCallback((next: TimelineData) => {
    if (next !== latestTimeline.current) setTimeline(userEdit(latestTimeline.current, next)); // else an undo step for nothing
  }, [setTimeline]);

  const clips = useClipDelete(latestTimeline, (next) => {
    commit(next);
    setSelection(null);
  });

  const toRel = (abs: string) => toRelativeProjectPath(abs, dir);

  const importMedia = async (kind: "video" | "audio", subdir: string) => {
    const picked = await dialogOpen({
      multiple: kind === "video",
      filters: [{ name: kind === "video" ? t`Video` : t`Audio`, extensions: kind === "video" ? VIDEO_EXT : AUDIO_EXT }],
    });
    if (!picked) return [];
    const files = Array.isArray(picked) ? picked : [picked];
    const out: Footage[] = [];
    for (const file of files) {
      const copied = await call("copy_asset_file", { sourcePath: file, targetDir: `${dir}/assets/${subdir}` });
      const rel = toRel(copied);
      const abs = await toAbsoluteProjectPath(rel, dir);
      const url = convertFileSrc(abs);
      out.push({ rel, duration: await probeDuration(url, kind, kind === "video" ? 5 : 0), name: stem(file), ...(kind === "video" ? { sound: await hasSound(url) } : {}) });
    }
    return out;
  };

  const placeMedia = async (rel: string, target: DropTarget) => {
    if (!dir || placing) return;
    setPlacing(true);
    try {
      const footage = await footageFrom(dir, rel);
      const current = latestTimeline.current;
      if ("replace" in target) {
        if (!current.segments.some((s) => s.id === target.replace)) return;
        commit(replaceFootage(current, target.replace, footage));
        setSelection({ type: "segment", id: target.replace });
      } else {
        const at = Math.min(target.insert, current.segments.length);
        const next = insertFootage(current, at, footage);
        commit(next);
        setSelection({ type: "segment", id: next.segments[at].id });
      }
    } catch (e: any) {
      showToast(t`Could not add the video: ${e?.message ?? e}`, "error");
    } finally {
      setPlacing(false);
    }
  };

  const useGeneratedAgain = async (seg: Segment) => {
    // Never made, as the user's own picture took its place first: it is made now.
    const guess = unmadeLength(work.parts, seg);
    if (guess) return commit(restoreFootage(latestTimeline.current, seg.id, guess));
    try {
      const abs = await toAbsoluteProjectPath(seg.replacedFrom!, dir);
      const duration = await probeDuration(convertFileSrc(abs), "video", 0);
      if (!(duration > 0)) throw new Error(seg.replacedFrom);
      commit(restoreFootage(latestTimeline.current, seg.id, duration));
    } catch (e: any) {
      showToast(t`The generated clip could not be found: ${e?.message ?? e}`, "error");
    }
  };

  const addVideos = async () => {
    try {
      const files = await importMedia("video", "video/user/timeline");
      if (!files.length) return;
      const current = latestTimeline.current;
      const found = selection?.type === "segment" ? current.segments.findIndex((s) => s.id === selection.id) : -1;
      const at = found >= 0 ? found + 1 : current.segments.length;
      const next = files.reduce((all, f, i) => insertFootage(all, at + i, f), current);
      commit(next);
      setSelection({ type: "segment", id: next.segments[at].id });
    } catch (e: any) {
      showToast(t`Could not add the video: ${e?.message ?? e}`, "error");
    }
  };

  const putSong = (file: Footage & { credit?: string }, time = player.time) => {
    const added = addSong(latestTimeline.current, file, time);
    commit(added.timeline);
    setSelection({ type: "sound", id: added.sound.id });
  };

  const placeMusic = async (source: string, name: string, credit?: string, time?: number) => {
    const rel = toRel(await call("copy_asset_file", { sourcePath: source, targetDir: `${dir}/${MUSIC_DIR}` }));
    const duration = await probeDuration(convertFileSrc((await toAbsoluteProjectPath(rel, dir)).split(String.fromCharCode(92)).join("/")), "audio", 0);
    putSong({ rel, name, duration, credit }, time);
  };

  const useProjectAudio = async (rel: string, time?: number) => {
    try {
      const name = stem(rel);
      if (!rel.startsWith(`${MUSIC_DIR}/`)) return await placeMusic(`${dir}/${rel}`, name, undefined, time);
      putSong({ rel, name, duration: await probeDuration(convertFileSrc(`${dir}/${rel}`), "audio", 0) }, time);
    } catch (e: any) {
      showToast(t`Could not add the music: ${e?.message ?? e}`, "error");
    }
  };

  const addProjectSound = async (picked: string, time: number, track?: number) => {
    try {
      // A render rewrites what is in assets/audio; only the music folder is left alone.
      const rel = picked.startsWith(`${MUSIC_DIR}/`) ? picked : toRel(await call("copy_asset_file", { sourcePath: `${dir}/${picked}`, targetDir: `${dir}/${MUSIC_DIR}` }));
      const duration = await probeDuration(convertFileSrc(`${dir}/${rel}`), "audio", 0);
      if (!duration) throw new Error(stem(rel));
      const added = addSound(latestTimeline.current, { rel, name: stem(rel), duration }, time, track);
      commit(added.timeline);
      setSelection({ type: "sound", id: added.sound.id });
    } catch (e: any) {
      showToast(t`Could not add the audio: ${e?.message ?? e}`, "error");
    }
  };

  const useLibraryTrack = async (track: LibraryTrack) => {
    setMusicOpen(false);
    try {
      await placeMusic(track.abs, track.title, track.credit);
    } catch (e: any) {
      showToast(t`Could not add the music: ${e?.message ?? e}`, "error");
    }
  };

  const addMusicFile = async () => {
    setMusicOpen(false);
    try {
      const [file] = await importMedia("audio", "audio/music");
      if (file) putSong(file);
    } catch (e: any) {
      showToast(t`Could not add the music: ${e?.message ?? e}`, "error");
    }
  };

  const addMusic = () => setMusicOpen(true);

  // Replaces the first subtitle track; lines on the added tracks stay.
  const withSubtitles = (subtitles: SubtitleCue[], message: string) => {
    commit(showTrack({ ...timeline, subtitles: [...subtitles, ...timeline.subtitles.filter((c) => c.track)] }, "subtitle:0"));
    showToast(message, "success");
  };

  const subtitlesFromNarration = async (base: TimelineData = timeline) => {
    let out: TimelineData = { ...base, subtitles: [] };
    const voices = (base.sounds ?? []).filter((s) => isVoice(s) && !s.muted);
    for (const file of new Set(voices.map((s) => s.subtitleFile))) {
      if (!file) continue;
      try {
        out = withVoiceLines(out, voices.filter((s) => s.subtitleFile === file).map((s) => s.id), parseTimedSrt(await readTextFile(await toAbsoluteProjectPath(file, dir))));
      } catch {
        // a narration without a subtitle file is simply skipped
      }
    }
    return out.subtitles;
  };

  const importSubtitleFile = async () => {
    if (!timeline.segments.length) return showToast(t`Add a video first, then import subtitles`, "error");
    const file = await dialogOpen({ multiple: false, filters: [{ name: t`Subtitles`, extensions: ["srt", "txt", "vtt"] }] });
    if (!file || Array.isArray(file)) return;
    try {
      const raw = await readTextFile(file);
      const timed = parseTimedSrt(raw);
      if (timed.length) {
        withSubtitles(cuesFromTimed(timeline, timed), t`${timed.length} subtitles imported`);
      } else {
        const blocks = parsePlainBlocks(raw);
        withSubtitles(autoTimeBlocks(timeline, blocks), t`${blocks.length} lines timed automatically. Drag them to adjust.`);
      }
    } catch (e: any) {
      showToast(t`Could not read the file: ${e?.message ?? e}`, "error");
    }
  };

  const fromNarration = async () => {
    const cues = await subtitlesFromNarration();
    if (!cues.length) return showToast(t`No narration subtitles found for these clips`, "error");
    withSubtitles(cues, t`${cues.length} subtitles added from the narration`);
  };

  const autoEdit = async () => {
    if (!timeline.segments.length) return;
    if (timeline.customized && !window.confirm(t`You have edited this timeline. Auto edit replaces your clip order. Continue?`)) return;
    const arranged = autoArrange(timeline);
    const fresh = timeline.subtitles.length ? timeline.subtitles : await subtitlesFromNarration(arranged);
    setTimeline({ ...arranged, subtitles: fresh, customized: false, removed: [] });
    showToast(t`Clips ordered, fades added and subtitles filled in`, "success");
  };

  const saveSrt = async () => {
    const cues = placedCues(listed(view), placed).map((c) => ({ start: c.globalStart, end: c.globalEnd, text: c.text }));
    const target = await dialogSave({ defaultPath: `${metadata.project_name || "subtitles"}.srt`, filters: [{ name: "SRT", extensions: ["srt"] }] });
    if (target) await writeTextFile(target, "\uFEFF" + cuesToSrt(cues)); // BOM: Windows players otherwise garble Japanese
  };

  const duplicate = (id: string) => {
    const made = duplicateClip(timeline, id);
    if (!made) return;
    commit(made.timeline);
    setSelection({ type: "segment", id: made.id });
  };

  const duplicateAudio = (id: string) => {
    const made = duplicateSound(timeline, id);
    if (!made) return;
    commit(made.timeline);
    setSelection({ type: "sound", id: made.sound.id });
  };

  const copySelected = (s: Selection) => {
    const c = copied(latestTimeline.current, s);
    if (c) clipboard = { dir, item: c };
    return !!c;
  };

  const cutSelected = (s: Selection) => {
    if (!copySelected(s)) return false;
    commit(withoutCopied(latestTimeline.current, s));
    setSelection(null);
    return true;
  };

  const show = (made: ReturnType<typeof pasted>) => {
    if (!made) return false;
    commit(made.timeline);
    setSelection(made.selection);
    return true;
  };

  const pasteNow = () => (clipboard?.dir === dir ? pasted(latestTimeline.current, clipboard.item, player.time) : null);

  const duplicateSelected = (s: Selection) => {
    if (s?.type === "segment") duplicate(s.id);
    else if (s?.type === "sound") duplicateAudio(s.id);
    else show(duplicated(latestTimeline.current, s));
  };

  const pasteItem = (): MenuEntry => ({ label: t`Paste`, icon: ClipboardPaste, kbd: "Ctrl V", disabled: !pasteNow(), onSelect: () => show(pasteNow()) });

  const clipboardItems = (s: Selection): MenuEntry[] => [
    { label: t`Cut`, icon: Scissors, kbd: "Ctrl X", onSelect: () => cutSelected(s) },
    { label: t`Copy`, icon: Copy, kbd: "Ctrl C", onSelect: () => copySelected(s) },
    pasteItem(),
    { label: t`Duplicate`, icon: CopyPlus, kbd: "Ctrl D", onSelect: () => duplicateSelected(s) },
    separator,
  ];

  const removeSegment = (id: string) => clips.remove([id]);

  const splitAudio = (id: string) => {
    const cut = splitSound(timeline, id, player.time);
    if (!cut) return showToast(t`Move the playhead inside the sound, away from its edges`, "error");
    commit(cut);
  };

  const split = () => {
    if (selection?.type === "sound") return splitAudio(selection.id);
    const next = splitAt(timeline, player.time);
    if (!next) return showToast(t`Move the playhead inside a clip's moving picture, at least half a second from its edges`, "error");
    player.set({ playing: false });
    commit(next);
    setSelection(null);
  };

  const removeCues = (ids: string[]) => {
    commit({ ...timeline, subtitles: timeline.subtitles.filter((c) => !ids.includes(c.id)) });
    setSelection(null);
  };

  const removeText = (id: string) => {
    commit({ ...timeline, texts: (timeline.texts ?? []).filter((x) => x.id !== id) });
    setSelection(null);
  };

  // A title + subtitle pair, 4 s long, on the clip under `time`.
  const addTextAt = (time: number, track = 0) => {
    const at = placed.find((p) => time < p.start + p.length) ?? placed[placed.length - 1];
    if (!at) return;
    const item = anchorCue<TextClip>(
      timeline,
      { id: newId(), segmentId: at.seg.id, start: 0, end: 0, ...(track ? { track } : {}), title: { text: t`Title` }, subtitle: { text: "" } },
      time,
      time + 4,
    );
    commit(showTrack({ ...timeline, texts: [...(timeline.texts ?? []), item] }, `text:${track}`));
    setSelection({ type: "text", id: item.id });
  };

  // `video`: B-roll over the whole frame or a picture-in-picture, from `rel` in the project or else a file dialog.
  const newOverlay = async (kind: OverlayKind | "broll" | "pip", time: number, rel?: string, track = 0) => {
    if (!dir) return;
    try {
      let picture;
      if (kind === "broll" || kind === "pip" || kind === "video") {
        const footage = rel ? await footageFrom(dir, rel) : (await importMedia("video", "video/user/timeline"))[0];
        if (!footage) return;
        picture = await videoOverlay(dir, footage, kind !== "pip");
        kind = "video";
      } else {
        picture = await makeOverlay(dir, kind);
      }
      if (!picture) return;
      const added = addOverlay(latestTimeline.current, time, kind as OverlayKind, picture, track);
      if (!added) return;
      commit(showTrack(added.timeline, `video:${track}`));
      player.set({ playing: false, time: added.at });
      setSelection({ type: "overlay", id: added.overlay.id });
    } catch (e: any) {
      showToast(t`Could not add that: ${e?.message ?? e}`, "error");
    }
  };

  const redrawOverlay = async (id: string, items: Item[]) => {
    const kind = latestTimeline.current.overlays?.find((o) => o.id === id)?.kind;
    if (!dir || !kind || kind === "video") return;
    try {
      const { path, items: drawn } = await drawOverlay(dir, kind, items);
      commit(patchOverlay(latestTimeline.current, id, { path, items: drawn }));
    } catch (e: any) {
      showToast(t`Could not draw the text: ${e?.message ?? e}`, "error");
    }
  };

  const overlayItems = (time: number, track = 0) => [
    { label: t`Banner`, icon: Square, onSelect: () => void newOverlay("banner", time, undefined, track) },
    { label: t`Text`, icon: Type, onSelect: () => void newOverlay("text", time, undefined, track) },
    { label: t`Image`, icon: ImageIcon, onSelect: () => void newOverlay("image", time, undefined, track) },
    separator,
    { label: t`B-roll (whole frame)`, icon: Film, onSelect: () => void newOverlay("broll", time, undefined, track) },
    { label: t`Picture-in-picture`, icon: Video, onSelect: () => void newOverlay("pip", time, undefined, track) },
  ];

  const addLayerMenu = (e: React.MouseEvent) =>
    openContextMenu(e, [
      { label: t`Video layer`, icon: Video, onSelect: () => commit(addLayer(timeline, "video")) },
      { label: t`Audio layer`, icon: Music, onSelect: () => commit(addLayer(timeline, "audio")) },
      { label: t`Text layer`, icon: Type, onSelect: () => commit(addLayer(timeline, "text")) },
      { label: t`Subtitle layer`, icon: Subtitles, onSelect: () => commit(addLayer(timeline, "subtitle")) },
      !!timeline.hidden?.length && separator,
      ...(timeline.hidden ?? []).map((key) => {
        const name = laneName(timeline, key);
        return { label: t`Restore ${name}`, icon: Undo2, onSelect: () => commit(showTrack(timeline, key)) };
      }),
    ]);

  // A card moved, resized or hidden lands as one commit (one undo step), on its leg or on every leg as the "Apply to" switch says.
  const [editCard, cardQuestion] = useCardEdit((id, patch, scope) => commit(editedCard(latestTimeline.current, id, patch, scope)));

  const nudge = (id: string, dx: number, dy: number) => {
    const k = keyedOf(timeline, { type: "overlay", id });
    if (!k) return;
    const [x, y] = k.value("position", player.time);
    const patch = setValue(k, "position", [x + dx, y + dy], player.time);
    if (patch.keys && (k.item as Overlay).card) editCard(id, patch);
    else commit(patchKeyed(timeline, k, patch));
  };

  const deleteOverlay = (id: string) => {
    commit(removeOverlay(timeline, id));
    setSelection(null);
  };

  const deleteSound = (id: string, sentence?: number) => {
    commit(sentence === undefined ? removeSound(timeline, id) : removeSentence(timeline, id, sentence));
    setSelection(null);
  };

  const stepSentence = (id: string, sentence: number, by: number) => {
    const part = placedSounds(timeline, placed).find((s) => partsOf(timeline, id).some((x) => x.id === s.id) && sentencesOn(s).includes(sentence));
    if (part) commit(moveSentence(timeline, id, sentence, sentenceSpan(part, sentence).from + by));
  };

  const keyRef = useRef({ selection, removeSegment, removeCues, removeText, deleteOverlay, deleteSound, stepSentence, split, nudge, timeline, total, commit, copySelected, cutSelected, duplicateSelected, show, pasteNow });
  keyRef.current = { selection, commit, copySelected, cutSelected, duplicateSelected, show, pasteNow, removeSegment, removeCues, removeText, deleteOverlay, deleteSound, stepSentence, split, nudge, timeline, total };

  const byTab = useRef(false); // how the focus last moved: with Tab, or with the mouse
  // A press in the timeline or the preview changes the selection before the field being typed in loses focus, which would drop its words.
  useEffect(() => {
    const onDown = (e: PointerEvent) => {
      byTab.current = false;
      const field = document.activeElement;
      if (field instanceof HTMLElement && field.matches("input, textarea") && field !== e.target && (e.target as Element).closest?.("[data-saves-typing]")) flushSync(() => field.blur());
    };
    window.addEventListener("pointerdown", onDown, true);
    return () => window.removeEventListener("pointerdown", onDown, true);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Tab") byTab.current = true;
      const target = e.target as HTMLElement | null;
      // In full screen the only input is the time slider, and Space, arrows, F and Esc go on working from it.
      if (!fullScreen.on && target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable)) return;
      // Behind an open dialog or menu these keys belong to it: Delete must not remove the selected clip under the Export window.
      if (document.querySelector('[role="dialog"], [role="menu"]')) return;
      if (fullScreen.on && !keyAllowedInFullScreen(e.key)) return;
      // Space presses the button the keyboard went to; after a mouse click it plays.
      if (e.key === " " && !fullScreen.on && byTab.current && target?.closest?.("button")) return;
      const k = keyRef.current;
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && "xcvd".includes(e.key.toLowerCase())) {
        const key = e.key.toLowerCase();
        if (key !== "v" && !k.selection) return;
        e.preventDefault();
        if (e.repeat) return;
        if (key === "x") k.cutSelected(k.selection);
        else if (key === "c") k.copySelected(k.selection);
        else if (key === "v") k.show(k.pasteNow());
        else k.duplicateSelected(k.selection);
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && k.selection?.type === "cue") {
        e.preventDefault();
        setSelection(cueSelection(k.timeline.subtitles.map((c) => c.id)));
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === " ") {
        e.preventDefault();
        if (player.playing) player.set({ playing: false });
        else {
          if (player.time >= k.total - 0.05) player.set({ time: 0 });
          player.set({ playing: true });
        }
      } else if ((e.key === "Delete" || e.key === "Backspace") && k.selection) {
        e.preventDefault();
        if (k.selection.type === "segment") k.removeSegment(k.selection.id);
        else if (k.selection.type === "text") k.removeText(k.selection.id);
        else if (k.selection.type === "overlay") k.deleteOverlay(k.selection.id);
        else if (k.selection.type === "sound") k.deleteSound(k.selection.id, k.selection.sentence);
        else k.removeCues(selectedCueIds(k.selection));
      } else if (k.selection?.type === "overlay" && e.key.startsWith("Arrow")) {
        e.preventDefault();
        const by = e.shiftKey ? 10 : 1;
        const [dx, dy] = { ArrowLeft: [-by, 0], ArrowRight: [by, 0], ArrowUp: [0, -by], ArrowDown: [0, by] }[e.key] ?? [0, 0];
        k.nudge(k.selection.id, dx, dy);
      } else if (k.selection?.type === "sound" && k.selection.sentence !== undefined && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
        e.preventDefault();
        k.stepSentence(k.selection.id, k.selection.sentence, e.key === "ArrowLeft" ? -0.1 : 0.1);
      } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        const step = e.shiftKey ? 5 : 1;
        player.set({ time: Math.min(k.total, Math.max(0, player.time + (e.key === "ArrowLeft" ? -step : step))) });
      } else if (e.key.toLowerCase() === "f" && !e.repeat && !e.ctrlKey && !e.metaKey) {
        void (fullScreen.on ? fullScreen.exit() : fullScreen.enter());
      } else if (e.key === "Escape") {
        if (fullScreen.on) void fullScreen.exit();
        else setRazor(false);
      } else if (e.key.toLowerCase() === "b" && !e.repeat && k.timeline.segments.length) {
        setRazor((on) => !on);
      } else if (e.key.toLowerCase() === "s" && !e.repeat && k.timeline.segments.length) {
        k.split();
      } else if (e.key.toLowerCase() === "m" && (k.selection?.type === "segment" || k.selection?.type === "sound")) {
        const { type, id } = k.selection;
        const sound = type === "sound" ? partsOf(k.timeline, id)[0] : voiceOf(k.timeline, id);
        if (sound) k.commit(patchSound(k.timeline, sound.id, { muted: !sound.muted }));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // The narration file whose sentences a clip or a voice plays, for VoicePiecesDialog; null for a clip with no narration.
  // `redo` only when the file is still this stop's: after a stop is added or removed, an old timeline's file numbers
  // point at the neighbouring stop (its name in the file name tells).
  const sentencesOf = (seg: ClipFiles): { file: string; title: string; redo?: (pieces: number[]) => void } | null => {
    const clip = routeClipOf(seg);
    if (clip === "intro" || clip === "overview")
      return {
        file: clip === "intro" ? "00_intro_narration" : "00_overview_narration",
        title: clip === "intro" ? t`Choose sentences of the intro to voice again` : t`Choose sentences of the overview to voice again`,
        redo: (pieces: number[]) => regenerateClip(clip, "voice", pieces),
      };
    const stopIndex = stopIndexOf(seg);
    const narration = narrationOf(seg);
    const info = stopIndex === null ? null : stopInfo(stopIndex);
    const stop = info && onlyNarration(info, narration);
    if (!narration || !seg.audio) return null;
    const file = stem(seg.audio);
    const ok = !!stop && (stop.hasArrivalVoice || stop.hasAttractionVoice) && fileIsStop(file, waypoints[stopIndex!]);
    return {
      file,
      title: t`Choose sentences of this narration to voice again`,
      redo: ok ? (pieces: number[]) => void regenerate(stopIndex!, "voice", narration, pieces) : undefined,
    };
  };

  // Narration files the running "Make again" job is voicing now.
  const voicingFiles = () => {
    const out = new Set<string>();
    if (regenBusy?.kind === "voice") for (const s of view.sounds ?? []) if (isVoice(s) && isBusyClip(voiceFiles(s.path), regenBusy)) out.add(sentencesOf(voiceFiles(s.path))?.file ?? "");
    return out;
  };

  const voiceRedo = (path: string) => {
    const s = !dir || isRendering ? null : sentencesOf(voiceFiles(path));
    return s?.redo ? { run: s.redo, busy: voicingFiles().has(s.file) } : null;
  };

  const openSentences = (s: ReturnType<typeof sentencesOf>) => s && setPiecesFor({ title: s.title, sources: [{ file: s.file, redo: s.redo }] });

  const speeds = (seg: Segment): MenuEntry[] => [
    ...[0.5, 0.75, 1, 1.25, 1.5, 2].map((v) => ({
      label: v === 1 ? t`Normal` : `${v}×`,
      checked: speedOf(seg) === v,
      onSelect: () => commit(editClip(latestTimeline.current, seg.id, { speed: v })),
    })),
    separator,
    {
      label: t`Set speed…`,
      onSelect: () => {
        setSelection({ type: "segment", id: seg.id });
        showGroup("clip", "speed");
        // The panel shows this clip's fields in the next frame.
        requestAnimationFrame(() => {
          const field = document.getElementById(SPEED_FIELD) as HTMLInputElement | null;
          field?.focus();
          field?.select();
        });
      },
    },
    { type: "label", label: t`This does not affect audio narration.` },
  ];

  const segmentMenu = (e: React.MouseEvent, clicked: Segment) => {
    const seg = clipFiles(timeline, clicked);
    const stopIndex = stopIndexOf(seg);
    const narration = narrationOf(seg);
    const info = stopIndex === null ? null : stopInfo(stopIndex);
    const stop = info && onlyNarration(info, narration);
    const sentences = sentencesOf(seg);
    const remake = (kind: RegenKind) => () => void regenerate(stopIndex!, kind, narration);
    const clip = routeClipOf(seg);
    const leg = legOf(seg);
    const remakeLeg = () => regenerateLeg(leg!, stopIndex ?? leg! - 1);
    // Clips map to their stop by file-name number; after stops changed, an old timeline's numbers point at the
    // wrong stop, so every Make-again here would rebuild a neighbour's files (same guard as the sentences dialog).
    const stale =
      (stopIndex !== null && !fileIsStop(stem(seg.audio ?? sourceOf(seg)), waypoints[stopIndex])) ||
      (leg !== null && !legIsCurrent(seg, waypoints));
    const staleNote = { type: "label" as const, label: t`This clip is from before the stops changed: rebuild the timeline first.` };
    openContextMenu(e, [
      ...clipboardItems({ type: "segment", id: seg.id }),
      placed.some((p) => p.seg.id === seg.id && player.time > p.start && player.time < p.start + p.length) && { label: t`Split at the playhead`, icon: Scissors, kbd: "S", onSelect: split },
      { label: t`Razor`, icon: Slice, kbd: "B", checked: razor, onSelect: () => setRazor(!razor) },
      separator,
      seg.kind !== "intro" && seg.kind !== "outro" && { label: t`Speed`, icon: Gauge, submenu: speeds(seg) },
      seg.id !== timeline.segments[timeline.segments.length - 1].id && { label: t`Transition`, icon: ChevronsRightLeft, submenu: [transitionFields(seg.id)] },
      audioItem(linkedSounds(timeline, [seg.id])),
      linkedSounds(timeline, [seg.id]).some(hasPauses) && magicItem({ type: "segment", id: seg.id }),
      separator,
      !!seg.replacedFrom && { label: t`Use the generated clip again`, icon: Undo2, onSelect: () => void useGeneratedAgain(seg) },
      leg !== null && { label: t`Make the walking clip again`, icon: Film, disabled: isRendering || !dir || stale, onSelect: remakeLeg },
      // The outro has no narration of its own: only its video.
      clip === "outro" && { label: t`Make the outro again`, icon: RotateCcw, disabled: isRendering || !dir, onSelect: () => void regenerateClip(clip, "video") },
      !!clip && clip !== "outro" && {
        label: clip === "intro" ? t`Make the intro again` : t`Make the overview again`,
        icon: RotateCcw,
        disabled: isRendering,
        submenu: [
          { label: t`Narration`, icon: Mic, onSelect: () => void regenerateClip(clip, "voice") },
          { label: t`Choose sentences to voice again...`, icon: FileText, disabled: !dir, onSelect: () => openSentences(sentences) },
          { label: t`Video`, icon: Film, onSelect: () => void regenerateClip(clip, "video") },
          // Voice first: the video follows the voice's length.
          { label: t`Narration and video`, icon: RotateCcw, onSelect: () => (regenerateClip(clip, "voice"), regenerateClip(clip, "video")) },
        ],
      },
      !!clip && separator,
      !!stop && {
        label: t`Make again for this stop`,
        icon: RotateCcw,
        disabled: isRendering,
        submenu: stale ? [staleNote] : [
          { label: t`Voice`, icon: Mic, disabled: !stop.hasArrivalVoice && !stop.hasAttractionVoice, onSelect: remake("voice") },
          // One narration file per clip.
          { label: t`Choose sentences to voice again...`, icon: FileText, disabled: !sentences?.redo, onSelect: () => openSentences(sentences) },
          { label: t`Subtitles`, icon: Subtitles, disabled: !stop.hasArrivalVoice && !stop.hasAttractionVoice, onSelect: remake("subtitles") },
          { label: t`Photo clip`, icon: Film, disabled: !stop.hasPhotos, onSelect: remake("photo") },
          {
            label: t`Voice and photo clip`,
            icon: RotateCcw,
            disabled: (!stop.hasArrivalVoice && !stop.hasAttractionVoice) || !stop.hasPhotos,
            onSelect: () => (remake("voice")(), remake("photo")()),
          },
          // Voice first: the walk follows the voice's length.
          ...(leg === null ? [] : [{
            label: t`Voice and walking clip`,
            icon: RotateCcw,
            disabled: !stop.hasArrivalVoice && !stop.hasAttractionVoice,
            onSelect: () => (remake("voice")(), remakeLeg()),
          }]),
        ],
      },
      !!stop && separator,
      separator,
      (seg.trimIn > 0 || seg.trimOut < seg.videoDuration) && {
        label: t`Reset trim`,
        onSelect: () => commit(editClip(timeline, seg.id, { trimIn: 0, trimOut: seg.videoDuration })),
      },
      { label: t`Full screen`, icon: Maximize, kbd: "F", onSelect: () => void fullScreen.enter() },
      separator,
      { label: t`Remove`, icon: Trash2, danger: true, kbd: "Del", onSelect: () => removeSegment(seg.id) },
    ]);
  };

  const soundMenu = (e: React.MouseEvent, s: PlacedSound, sentence?: number) => {
    const name = s.label;
    const voice = isVoice(s);
    const files = voiceFiles(s.path);
    const clip = voice ? routeClipOf(files) : null;
    const stopIndex = voice ? stopIndexOf(files) : null;
    const known = stopIndex !== null && fileIsStop(stem(s.path), waypoints[stopIndex]);
    const sentences = voice ? sentencesOf(files) : null;
    const choose = { label: t`Choose sentences to voice again...`, icon: FileText, disabled: !dir || !sentences?.redo, onSelect: () => openSentences(sentences) };
    openContextMenu(e, [
      ...clipboardItems({ type: "sound", id: s.id, sentence }),
      (clip === "intro" || clip === "overview") && {
        label: clip === "intro" ? t`Make the intro again` : t`Make the overview again`,
        icon: RotateCcw,
        disabled: isRendering,
        submenu: [{ label: t`Narration`, icon: Mic, onSelect: () => void regenerateClip(clip, "voice") }, choose],
      },
      stopIndex !== null && {
        label: t`Make again for this stop`,
        icon: RotateCcw,
        disabled: isRendering,
        submenu: known
          ? [{ label: t`Voice`, icon: Mic, onSelect: () => void regenerate(stopIndex, "voice", narrationOf(files)) }, choose]
          : [{ type: "label" as const, label: t`This clip is from before the stops changed: rebuild the timeline first.` }],
      },
      (!!clip || stopIndex !== null) && separator,
      !!splitSound(timeline, s.id, player.time) && { label: t`Split at the playhead`, icon: Scissors, kbd: "S", onSelect: () => splitAudio(s.id) },
      audioItem([s]),
      hasPauses(s) && magicItem({ type: "sound", id: s.id }),
      {
        label: voice ? (s.muted ? t`Unmute narration` : t`Mute narration`) : s.muted ? t`Unmute ${name}` : t`Mute ${name}`,
        icon: s.muted ? Volume2 : VolumeX,
        kbd: "M",
        onSelect: () => commit(patchSound(timeline, s.id, { muted: !s.muted })),
      },
      voice && {
        label: s.link ? t`Unlink narration` : t`Link narration to clip`,
        icon: s.link ? UnlinkIcon : LinkIcon,
        onSelect: () => commit((s.link ? unlinkSound : linkSound)(timeline, s.id)),
      },
      separator,
      { label: t`Remove`, icon: Trash2, danger: true, kbd: "Del", onSelect: () => deleteSound(s.id, sentence) },
    ]);
  };

  const cueMenu = (e: React.MouseEvent, cue: { id: string }) => {
    const picked = selectedCueIds(selection);
    const ids = picked.includes(cue.id) ? picked : [cue.id];
    const unlinked = timeline.subtitles.filter((c) => ids.includes(c.id)).every((c) => !c.voice);
    const linked = setCuesLinked(timeline, ids, unlinked);
    const can = !unlinked || linked.subtitles.some((c) => c.voice && ids.includes(c.id)); // is there a voice to link to
    openContextMenu(e, [
      ...clipboardItems(cueSelection(ids)),
      can && { label: unlinked ? t`Link to voice` : t`Unlink from voice`, icon: unlinked ? LinkIcon : UnlinkIcon, onSelect: () => commit(linked) },
      can && separator,
      { label: ids.length > 1 ? t`Delete ${ids.length} subtitles` : t`Delete subtitle`, icon: Trash2, danger: true, kbd: "Del", onSelect: () => removeCues(ids) },
    ]);
  };

  const audioItem = (sounds: { id: string; group?: string }[]): MenuEntry | false => {
    const ids = [...new Set(sounds.map(voiceKey))].map((key) => sounds.find((s) => voiceKey(s) === key)!.id);
    return !!ids.length && { label: t`Audio`, icon: Volume2, submenu: [{ type: "panel", render: () => <SoundMenu ids={ids} commit={commit} /> }] };
  };

  const magicItem = (scope: Selection): MenuEntry => ({ label: t`Magic cut`, icon: WandSparkles, onSelect: () => setPausesOf({ scope }) });

  const transitionFields = (id: string): MenuEntry => ({ type: "panel", render: () => <TransitionMenu id={id} commit={commit} /> });

  const textMenu = (e: React.MouseEvent, item: { id: string }) =>
    openContextMenu(e, [...clipboardItems({ type: "text", id: item.id }), { label: t`Delete title`, icon: Trash2, danger: true, kbd: "Del", onSelect: () => removeText(item.id) }]);

  const bannerMenu = (e: React.MouseEvent, o: Overlay) =>
    openContextMenu(e, [...clipboardItems({ type: "overlay", id: o.id }), { label: t`Remove`, icon: Trash2, danger: true, kbd: "Del", onSelect: () => deleteOverlay(o.id) }]);

  const laneMenu = (e: React.MouseEvent, time: number, lane: Lane, track = 0) => {
    if (lane === "video") openContextMenu(e, [{ label: t`Add video`, icon: Video, onSelect: addVideos }, pasteItem()]);
    else if (lane === "voice") {
      // Every narration's sentences in one list, in timeline order (a file played by two clips once).
      const sources = new Map<string, PiecesSource>();
      for (const v of placedSounds(view, placed).filter(isVoice).sort((a, b) => a.globalStart - b.globalStart)) {
        const s = sentencesOf(voiceFiles(v.path));
        if (s && !sources.has(s.file)) sources.set(s.file, { file: s.file, label: view.segments.find((x) => x.id === v.link?.clip)?.label ?? v.label, redo: s.redo });
      }
      openContextMenu(e, [
        {
          label: t`All narration sentences...`,
          icon: FileText,
          disabled: isRendering || !dir || !sources.size,
          onSelect: () => setPiecesFor({ title: t`All narration sentences`, sources: [...sources.values()] }),
        },
        pasteItem(),
      ]);
    }
    else if (lane === "overlay") {
      if (timeline.segments.length) openContextMenu(e, [...overlayItems(time, track), separator, pasteItem()]);
    }
    else if (lane === "text") openContextMenu(e, [{ label: t`Add title here`, icon: Plus, onSelect: () => addTextAt(time, track) }, pasteItem()]);
    else if (lane === "music") openContextMenu(e, [{ label: t`Add music`, icon: Music, onSelect: addMusic }, pasteItem(), timeline.sounds?.some(isSong) && { label: t`Remove music`, icon: Trash2, danger: true, onSelect: () => commit(withoutSongs(timeline)) }]);
    else
      openContextMenu(e, [
        {
          label: t`Add subtitle here`,
          icon: Plus,
          onSelect: () => {
            const at = placed.find((p) => time < p.start + p.length) ?? placed[placed.length - 1];
            if (!at) return;
            const cue = placeCue(timeline, { id: newId(), start: 0, end: 0, text: t`New subtitle`, ...(track ? { track, style: { position: "top" as const } } : {}) }, time, time + 2);
            commit({ ...timeline, subtitles: [...timeline.subtitles, cue] });
            setSelection({ type: "cue", id: cue.id });
          },
        },
        { label: t`From narration`, icon: Sparkles, onSelect: fromNarration },
        { label: t`From a file…`, icon: FileText, onSelect: importSubtitleFile },
        separator,
        pasteItem(),
      ]);
  };

  const subtitleMenu = (e: React.MouseEvent) =>
    openContextMenu(
      { clientX: e.currentTarget.getBoundingClientRect().left, clientY: e.currentTarget.getBoundingClientRect().bottom + 4, preventDefault: () => e.preventDefault(), stopPropagation: () => e.stopPropagation() },
      [
        { label: t`From narration`, icon: Sparkles, onSelect: fromNarration },
        { label: t`From a file…`, icon: FileText, onSelect: importSubtitleFile },
      ],
    );

  const overlayMenu = (e: React.MouseEvent) =>
    openContextMenu(
      { clientX: e.currentTarget.getBoundingClientRect().left, clientY: e.currentTarget.getBoundingClientRect().bottom + 4, preventDefault: () => e.preventDefault(), stopPropagation: () => e.stopPropagation() },
      overlayItems(player.time),
    );

  const empty = timeline.segments.length === 0;
  const animated = useMemo(() => !!keyedOf(timeline, selection), [timeline, selection]);
  const used = useMemo(() => usedFiles(timeline, waypoints, settings?.logo?.file), [timeline.segments, timeline.sounds, timeline.overlays, waypoints, settings?.logo?.file]);

  return (
    <div className="flex flex-col h-full w-full px-4 pb-1">
      <CardsBanner />
      {cardQuestion}

      <div ref={sharedRef} className="flex-1 min-h-0 flex flex-col">
      <div className="flex flex-1 min-h-0 gap-3">
        {animated && <KeyframesPanel timeline={timeline} selection={selection} commit={commit} onCardEdit={editCard} onClose={() => setSelection(null)} />}
        {!animated && mediaOpen && dir && (
          <MediaPanel
            dir={dir}
            refreshKey={used}
            used={used}
            empty={empty}
            canReplace={selection?.type === "segment"}
            busy={placing}
            onAdd={(rel) => void placeMedia(rel, { insert: timeline.segments.length })}
            onReplace={(rel) => selection?.type === "segment" && void placeMedia(rel, { replace: selection.id })}
            onMusic={(rel) => void useProjectAudio(rel)}
            onSound={(rel) => void addProjectSound(rel, player.time)}
            onTitle={() => addTextAt(player.time)}
            onSubtitles={subtitleMenu}
            onBanner={() => void newOverlay("banner", player.time)}
          />
        )}
        <div className="flex-1 min-w-0 flex flex-col">
          <Preview timeline={view} projectDir={dir} selection={selection} onSelect={setSelection} commit={commit} onCardEdit={editCard} large={large} onToggleLarge={toggleLarge} walks={walks} makingWalks={makingWalks} onNeedWalk={makeLive} />
        </div>
        <aside className="w-72 shrink-0 flex flex-col min-h-0 overflow-hidden rounded-[20px] bg-panel">
          <Inspector
            timeline={timeline}
            selection={selection}
            onSelect={setSelection}
            total={total}
            commit={commit}
            onDuplicate={duplicate}
            onRemoveSegment={removeSegment}
            onRemoveCues={removeCues}
            onSaveSrt={saveSrt}
            onRedrawOverlay={redrawOverlay}
            onCardEdit={editCard}
            voiceRedo={voiceRedo}
          />
        </aside>
      </div>

      <VideoSizeBar height={timelineH} onResize={resizeTimeline} />
      <section aria-label={t`Timeline`} className="shrink-0 flex flex-col overflow-hidden rounded-[20px] bg-panel" style={{ height: timelineH + TIMELINE_TOOLS_H }}>
        <div className="flex shrink-0 items-center gap-0.5 px-2.5" style={{ height: TIMELINE_TOOLS_H }}>
          <button type="button" aria-label={t`Media`} aria-pressed={mediaOpen} onClick={() => setMediaOpen((v) => !v)} className={`${toolButton} ${mediaOpen ? "bg-raised" : ""}`}>
            <Images className="w-4 h-4" />
            <Tip label={t`Media`} align="start" />
          </button>
          <button type="button" aria-label={t`Add video`} onClick={addVideos} className={toolButton}>
            <Video className="w-4 h-4" />
            <Tip label={t`Add video`} />
          </button>
          <button type="button" aria-label={t`Add music`} onClick={addMusic} className={toolButton}>
            <Music className="w-4 h-4" />
            <Tip label={t`Add music`} />
          </button>
          <button type="button" aria-label={t`Add title`} onClick={() => addTextAt(player.time)} disabled={empty} className={toolButton}>
            <Type className="w-4 h-4" />
            <Tip label={t`Add title`} />
          </button>
          <button type="button" aria-label={t`Subtitles`} onClick={subtitleMenu} disabled={empty} className={toolButton}>
            <Subtitles className="w-4 h-4" />
            <Tip label={t`Subtitles`} />
          </button>
          <button type="button" aria-label={t`Add a banner, text, an image or a video`} onClick={overlayMenu} disabled={empty} className={toolButton}>
            <Layers className="w-4 h-4" />
            <Tip label={t`Add a banner, text, an image or a video`} />
          </button>
          <span className="w-px h-5 mx-1.5 bg-zinc-200 dark:bg-white/10" />
          <button type="button" aria-label={t`Split at the playhead`} onClick={split} disabled={empty} className={toolButton}>
            <Scissors className="w-4 h-4" />
            <Tip label={t`Split at the playhead (S)`} />
          </button>
          <button type="button" aria-label={t`Razor`} aria-pressed={razor} onClick={() => setRazor((on) => !on)} disabled={empty} className={`${toolButton} ${razor ? "bg-raised" : ""}`}>
            <Slice className="w-4 h-4" />
            <Tip label={t`Razor (B)`} />
          </button>
          <button type="button" aria-label={t`Magic cut`} onClick={() => setPausesOf({ scope: selection?.type === "segment" || (selection?.type === "sound" && timeline.sounds?.some((s) => s.id === selection.id && hasPauses(s))) ? selection : null })} disabled={empty} className={toolButton}>
            <WandSparkles className="w-4 h-4" />
            <Tip label={t`Magic cut`} />
          </button>
          <button type="button" aria-label={t`Auto edit`} onClick={autoEdit} disabled={empty} className={toolButton}>
            <Sparkles className="w-4 h-4" />
            <Tip label={t`Auto edit: order clips, add fades and subtitles`} />
          </button>
          <button type="button" aria-label={t`Regenerate parts`} onClick={() => setRegenerateOpen(true)} disabled={(!work.jobs.length && !work.pageLayout) || isRendering} className={toolButton}>
            <RotateCcw className="w-4 h-4" />
            <Tip label={t`Regenerate parts`} />
          </button>
          <div className="flex-1" />
          <BackgroundStatus />
          {regenBusy && <RegenQueueCard busy={regenBusy} waiting={regenWaiting} label={regenLabel} />}
          <button type="button" aria-label={t`Zoom out`} onClick={() => setPps((v) => Math.max(3, v / 1.3))} className={toolButton}>
            <ZoomOut className="w-4 h-4" />
            <Tip label={t`Zoom out`} />
          </button>
          <button type="button" aria-label={t`Fit to window`} onClick={() => total > 0 && setPps(Math.min(80, Math.max(3, (window.innerWidth - 260) / total)))} className={toolButton}>
            <Maximize className="w-4 h-4" />
            <Tip label={t`Fit to window`} />
          </button>
          <button type="button" aria-label={t`Zoom in`} onClick={() => setPps((v) => Math.min(240, v * 1.3))} className={toolButton}>
            <ZoomIn className="w-4 h-4" />
            <Tip label={t`Zoom in`} align="end" />
          </button>
        </div>
        <TimelinePane
          timeline={view}
          projectDir={dir}
          selection={selection}
          pps={pps || 20}
          razor={razor && !empty}
          onZoom={setPps}
          onSelect={setSelection}
          setDraft={setDraft}
          commit={commit}
          onCardEdit={editCard}
          onSegmentMenu={segmentMenu}
          onJoinMenu={(e, id) => openContextMenu(e, [transitionFields(id)])}
          onRemoveClips={clips.remove}
          onSoundMenu={soundMenu}
          onCueMenu={cueMenu}
          onTextMenu={textMenu}
          onOverlayMenu={bannerMenu}
          onLaneMenu={laneMenu}
          onAddText={addTextAt}
          onMediaDrop={(rel, target) => void placeMedia(rel, target)}
          onBrollDrop={(rel, time, track) => void newOverlay("broll", time, rel, track)}
          onAddLayer={addLayerMenu}
          onMusicDrop={(rel, time) => void useProjectAudio(rel, time)}
          onSoundDrop={(rel, time, track) => void addProjectSound(rel, time, track)}
          busyJob={regenBusy}
        />
      </section>
      </div>

      {musicOpen && <MusicPicker onPick={useLibraryTrack} onChooseFile={addMusicFile} onClose={() => setMusicOpen(false)} />}
      {piecesFor && dir && (
        <VoicePiecesDialog dir={dir} title={piecesFor.title} sources={piecesFor.sources} busy={voicingFiles()} onClose={() => setPiecesFor(null)} />
      )}
      {clips.question}
      {pausesOf && <MagicCutDialog timeline={timeline} scope={pausesOf.scope} projectDir={dir} commit={commit} onClose={() => setPausesOf(null)} />}
      {regenerateOpen && <RegenerateDialog onExport={() => setExportOpen("again")} onClose={() => setRegenerateOpen(false)} />}
      {exportOpen && <ExportDialog again={exportOpen === "again"} timeline={timeline} walks={walks} projectDir={dir} projectName={metadata.project_name} onClose={() => setExportOpen(false)} />}
    </div>
  );
}
