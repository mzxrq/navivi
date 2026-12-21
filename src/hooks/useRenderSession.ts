import { nextExportPath } from "../features/editor/exportPath";
import { takeForcedRender } from "../services/renderOptions";
import { setAside, settleAside } from "../utils/setAside";
import { t } from "@lingui/core/macro";
import { convertFileSrc } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { join } from "@tauri-apps/api/path";
import { exists, readDir, readTextFile } from "@tauri-apps/plugin-fs";
import { useEffect, useRef, useState } from "react";
import { useUI } from "./useUI";
import { useWorkspace } from "./useWorkspace";
import { loadTimelineManifest, probeDuration, saveTimelineManifest, toAbsoluteProjectPath } from "../services/fileSystem";
import { detectHardwareSpec } from "../utils/hardwareDetection";
import { exportOptionsFrom } from "../features/editor/model";
import type { TimelineData } from "../features/editor/model";
import { refreshRouteClip, refreshStopMedia } from "../services/stopRegen";
import { splitOpening } from "../utils/overviewScript";
import { addWarning, appendPipelineOutput, appendSystemMessage, emptyPipelineLog, RenderWarning } from "../utils/pipelineLog";
import { PronunciationFix, ReviewEdits, ReviewRow, ReviewSelection } from "../components/ui/render/ReviewStep";
import { db } from "../services/db";
import { runStage } from "../services/sidecar";
import { announceSetupRequired, announceVcRuntimeMissing, isSetupRequired, isVcRuntimeMissing } from "../services/setup";
import { GLOBAL_DICTIONARY_KEY } from "../config/constants";
import { sameWord } from "../utils/autoReadings";
import { reviewClips } from "../utils/reviewClips";
import { routeState } from "../utils/routeState";
import { call } from "../services/backend";

export type WizardStep = "generating" | "verifying" | "exporting" | "finished";

/** Everything the render screen knows and does; RenderOverlay and its views only draw it. */
export function useRenderSession() {
  const {
    isRendering,
    setIsRendering,
    setEditorMode,
    showToast,
    isRenderCollapsed,
    setIsRenderCollapsed,
    markedWaypointIds,
    setMarkedWaypointIds,
    generationSessionInfo,
    setGenerationSessionInfo,
    currentView,
    isBackgroundRender,
    setIsBackgroundRender,
    setIsBackgroundBusy,
  } = useUI();
  const {
    metadata,
    settings,
    waypoints,
    updateWaypoint,
    updateSettings,
    autoLoadTimeline,
    adoptRenderedOverview,
    saveProject,
    setActiveWaypointId,
    timeline,
    setTimeline,
    routeSegments,
  } = useWorkspace();

  const [step, setStep] = useState<WizardStep>("generating");
  const [progress, setProgress] = useState(0);
  const [pipelineLog, setPipelineLog] = useState(emptyPipelineLog);
  const pushSystemLog = (message: string, kind: "system" | "error" = "system") =>
    setPipelineLog((prev) => appendSystemMessage(prev, message, kind));
  const [status, setStatus] = useState<
    "processing" | "success" | "error" | "cancelling"
  >("processing");
  const [renderAttempt, setRenderAttempt] = useState(0);

  // Review State
  const [reviewRows, setReviewRows] = useState<ReviewRow[]>([]);
  const [selection, setSelection] = useState<ReviewSelection>({});
  const [edits, setEdits] = useState<ReviewEdits>({});
  const [isRedoing, setIsRedoing] = useState(false);
  const [saveRequest, setSaveRequest] = useState<{ done: () => void; fail: (error: unknown) => void } | null>(null);
  const [activeAudioId, setActiveAudioId] = useState<string | null>(null);
  const [redoInBackground, setRedoInBackground] = useState(true);
  const [backgroundLabel, setBackgroundLabel] = useState("");
  // The finish handler lives in an effect closure, so it reads what the editor looks like now through this.
  // A full generation shrunk to the corner while the timeline editor shows the last built version.
  const previewRun = useRef(false);
  const live =useRef({ timeline, settings, background: isBackgroundRender, collapsed: isRenderCollapsed, warned: false });
  live.current = { timeline, settings, background: isBackgroundRender, collapsed: isRenderCollapsed, warned: pipelineLog.warnings.length > 0 };
  const [exportWarnings, setExportWarnings] = useState<RenderWarning[]>([]);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  // Audio Regeneration State

  // Quick Export & Exporting State
  const [isQuickExportDone, setIsQuickExportDone] = useState(false);
  const [exportedVideoPath, setExportedVideoPath] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  // Only takes effect in the stacked (< lg) layout; side-by-side always shows the log.
  const [isLogOpen, setIsLogOpen] = useState(true);

  // The ring follows the pipeline's own "[n/N]" stage counter (see
  // utils/pipelineLog.ts); finishing, resetting and exporting set it directly.
  useEffect(() => {
    if (pipelineLog.progress > 0) {
      setProgress((prev) => Math.max(prev, pipelineLog.progress));
    }
  }, [pipelineLog.progress]);

  // Hardware spec detection
  const hardwareSpec = detectHardwareSpec(settings.hardware_spec_override);
  const pickedClips = reviewRows.filter((r) => selection[r.id]?.video).length;
  const pickedVoices = reviewRows.filter((r) => selection[r.id]?.voice && r.voice).length;

  useEffect(() => {
    setIsBackgroundBusy(isRendering && isBackgroundRender && step === "generating" && status !== "error");
  }, [isRendering, isBackgroundRender, step, status, setIsBackgroundBusy]);

  // Track elapsed time during generation or export
  useEffect(() => {
    let interval: number | undefined;
    if (
      isRendering &&
      (step === "generating" || step === "exporting") &&
      status === "processing"
    ) {
      interval = window.setInterval(() => {
        setElapsedSeconds((prev) => prev + 1);
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [isRendering, step, status]);

  // Reset timer on new render
  useEffect(() => {
    if (!isRendering) {
      setElapsedSeconds(0);
      setIsRenderCollapsed(false);
      setIsRedoing(false);
      setIsBackgroundRender(false);
      setBackgroundLabel("");
      previewRun.current = false;
    }
  }, [isRendering, setIsRenderCollapsed, setIsBackgroundRender]);

  // Pipeline Execution & Event Listeners
  useEffect(() => {
    if (!isRendering) {
      setStep("generating");
      setProgress(0);
      setPipelineLog(emptyPipelineLog());
      setStatus("processing");
      setActiveAudioId(null);
      setReviewRows([]);
      setSelection({});
      setEdits({});
      setIsQuickExportDone(false);
      setExportedVideoPath(null);
      if (audioRef.current) audioRef.current.pause();
      return;
    }

    const configPath = `${metadata.directory_path}/job_config.json`;

    setPipelineLog(appendSystemMessage(emptyPipelineLog(), t`renderTerminalMessage`));

    // stdout and stderr go through the same parser: the tracker writes to
    // stderr, main.py's JSON result to stdout, and ffmpeg/Python logging to
    // either. utils/pipelineLog.ts decides what is progress, warning or error.
    const onPipelineOutput = (event: { payload: string }) =>
      setPipelineLog((prev) => appendPipelineOutput(prev, event.payload));

    // listen() resolves asynchronously: if this effect is cleaned up first
    // (retry, StrictMode re-mount), unregister as soon as it resolves instead
    // of leaking listeners that would print every line twice.
    let disposed = false;
    const unlisteners: Array<() => void> = [];
    const track = (unlisten: () => void) => {
      if (disposed) unlisten();
      else unlisteners.push(unlisten);
    };

    const setupListeners = async () => {
      track(await listen<string>("render-log", onPipelineOutput));
      track(await listen<string>("render-error", onPipelineOutput));

      track(await listen<string>(
        "render-finish",
        async (event) => {
          await settleAside(event.payload === "Success" || event.payload.includes("complete"));
          if (metadata.directory_path) await adoptRenderedOverview(metadata.directory_path);
          if (
            event.payload === "Success" ||
            event.payload.includes("complete")
          ) {
            setProgress(100);
            setMarkedWaypointIds([]); // kept after a failed run, so the next Resume redoes the same stops
            pushSystemLog(t`renderFinishSuccessMessage`);

            if (previewRun.current) {
              previewRun.current = false;
              setIsBackgroundRender(false);
              setIsRenderCollapsed(false);
            } else if (live.current.background) {
              await finishBackgroundRun();
              return;
            }

            if (metadata.directory_path) {
              await autoLoadTimeline(metadata.directory_path);
            }

            // Branch: Quick Export vs Asset Review
            if (settings.quick_export) {
              await handleStitchAndExport(true);
            } else {
              await buildReviewRows();
              setStep("verifying");
            }
          } else if (event.payload === "Cancelled") {
            pushSystemLog(t`renderFinishCancelMessage`);
            setIsRendering(false);
          } else {
            setStatus("error");
            pushSystemLog(t`renderFinishErrorMessage`, "error");
          }
        },
      ));

      // Never start a render from an effect run that has already been torn down.
      if (disposed) return;
      call("start_render", { configPath, force: takeForcedRender() || undefined }).catch((err) => {
        if (isSetupRequired(err)) announceSetupRequired();
        if (isVcRuntimeMissing(err)) announceVcRuntimeMissing();
        setStatus("error");
        void settleAside(false);
        pushSystemLog(t`Failed to invoke Python render: ${err}`, "error");
      });
    };

    // A listener that cannot be registered would leave the overlay at "processing" for good; say so instead.
    setupListeners().catch((err) => {
      if (disposed) return;
      setStatus("error");
      void settleAside(false);
      pushSystemLog(t`Failed to invoke Python render: ${err}`, "error");
    });

    return () => {
      disposed = true;
      unlisteners.splice(0).forEach((unlisten) => unlisten());
    };
  }, [isRendering, renderAttempt]);

  // Construct Review Items for Generated Assets
  const savingRef = useRef(false);
  useEffect(() => {
    if (!saveRequest || savingRef.current) return;
    savingRef.current = true;
    saveProject().then(
      () => saveRequest.done(),
      (error) => saveRequest.fail(error),
    ).finally(() => {
      savingRef.current = false;
      setSaveRequest(null);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [saveRequest]);

  const stageText = () => {
    // Named after the current "[n/N]" stage, with the
    // live item counter (e.g. "3/5") from the tracker's
    // latest line — never from ffmpeg or warnings.
    const stageId = pipelineLog.stages[pipelineLog.stages.length - 1]?.id;
    const current = pipelineLog.current;
    if (!current) return t`Initializing pipeline...`;

    const fractionMatch =
      current.match(/\b(\d+\/\d+)\b/);
    const prog = fractionMatch
      ? ` ${fractionMatch[1]}`
      : "";

    if (stageId === "gps")
      return t`Parsing Maps & GPS Data${prog}...`;
    if (stageId === "narration")
      return t`Synthesizing AI Voiceovers${prog}...`;
    if (stageId === "subtitles")
      return t`Generating Subtitles${prog}...`;
    if (stageId === "attractions")
      return t`Rendering Media & Animations${prog}...`;
    if (stageId === "route")
      return t`Rendering Route Video${prog}...`;
    if (stageId === "finish")
      return t`Finalizing Project Timeline...`;

    return current;
  };

  // ── Review step ────────────────────────────────────────────────────────────
  const pad2 = (n: number) => String(n).padStart(2, "0");

  const buildReviewRows = async () => {
    const dir = metadata?.directory_path;
    if (!dir) return;
    let audioDir = await join(dir, "assets", "audio");
    if (!(await exists(audioDir))) {
      const legacy = await join(dir, "audio");
      if (await exists(legacy)) audioDir = legacy;
    }

    let audioFiles: string[] = [];
    try {
      if (await exists(audioDir)) {
        audioFiles = (await readDir(audioDir)).map((e) => e.name).filter((n): n is string => !!n);
      }
    } catch (e) {
      console.warn("Could not inspect audio directory:", e);
    }

    // The narration of a clip: its audio file, and the script it was made from (the note beside the audio if the project has none).
    const voiceFrom = async (audioPath: string | undefined, script: string) => {
      if (!audioPath || !(await exists(audioPath))) return undefined;
      let text = script;
      if (!text.trim()) {
        try {
          if (await exists(`${audioPath}.txt`)) text = (await readTextFile(`${audioPath}.txt`)).trim();
        } catch {
          // no note: the text stays empty
        }
      }
      return { text, audioPath };
    };
    const voiceFor = async (prefix: string, script: string) => {
      const file = audioFiles.find((f) => f.startsWith(prefix) && f.endsWith(".wav"));
      return file ? voiceFrom(await join(audioDir, file), script) : undefined;
    };

    const manifest = await loadTimelineManifest(dir);
    const rows: ReviewRow[] = [];
    // The overview narration's opening has its own voice file when it plays on the intro: each clip shows its own part.
    const overviewScript = metadata.overview_narration || "";
    const openingVoice = await voiceFor("00_intro_narration", splitOpening(overviewScript).opening);
    for (const clip of reviewClips(manifest?.video_tracks ?? [], waypoints)) {
      const { id, fileName, filePath, wp, wpIndex, voiceStop } = clip;
      const base = { id, fileName, filePath, videoUrl: convertFileSrc(filePath) };

      if (clip.kind === "overview") {
        rows.push({
          ...base,
          kind: "overview",
          title: t`Route overview`,
          voice: await voiceFor("00_overview", openingVoice ? splitOpening(overviewScript).body : overviewScript),
        });
      } else if (clip.kind === "leg") {
        const n = clip.legNumber!;
        const fromName = clip.from ? clip.from.name : t`Start`;
        const toName = clip.to ? clip.to.name : t`End`;
        const title = t`Leg ${n}: ${fromName} → ${toName}`;
        const script = (clip.narration === "attraction" ? voiceStop?.attractionNarration : voiceStop?.arrivingNarration) || "";
        rows.push({
          ...base,
          kind: "leg",
          title: (clip.part ?? 1) > 1 ? `${title} (${clip.part})` : title,
          wpId: wp?.id,
          wpIndex,
          voiceWpId: voiceStop?.id,
          narration: clip.narration,
          // No stop to write an edit back to (renamed or removed since the render): no voice to edit.
          voice: voiceStop ? await voiceFrom(clip.voiceFile, script) : undefined,
        });
      } else if (clip.kind === "attraction") {
        const stopName = wp ? wp.name : t`Stop`;
        const script = voiceStop?.attractionNarration || "";
        rows.push({
          ...base,
          kind: "attraction",
          title: t`At ${stopName}`,
          wpId: wp?.id,
          wpIndex,
          voiceWpId: voiceStop?.id,
          narration: clip.narration,
          voice: clip.voiceFile ? await voiceFrom(clip.voiceFile, script) : await voiceFor(`04_attraction_${pad2(wpIndex ?? 0)}_`, script),
        });
      } else if (clip.kind === "intro" && openingVoice) {
        rows.push({ ...base, kind: "overview", title: t`Title card`, voice: openingVoice });
      } else {
        const title = clip.kind === "intro" ? t`Title card` : clip.kind === "outro" ? t`Ending card` : fileName;
        rows.push({ ...base, kind: "other", title });
      }
    }
    setReviewRows(rows);
  };

  // Play / pause a clip's narration
  const handlePlay = (row: ReviewRow) => {
    if (!row.voice) return;
    if (activeAudioId === row.id) {
      audioRef.current?.pause();
      setActiveAudioId(null);
      return;
    }
    audioRef.current?.pause();
    const audio = new Audio(`${convertFileSrc(row.voice.audioPath)}?t=${Date.now()}`);
    audio.onended = () => setActiveAudioId(null);
    audio.onerror = () => {
      showToast(t`Could not load audio for ${row.title}`, "error");
      setActiveAudioId(null);
    };
    audioRef.current = audio;
    audio.play();
    setActiveAudioId(row.id);
  };

  // saveProject reads the state of the render it belongs to, so changes made a moment ago need one render before saving.
  const saveAfterRender = () => new Promise<void>((resolve, reject) => setSaveRequest({ done: resolve, fail: reject }));

  const applyPronunciationFixes = async (fixes: PronunciationFix[]) => {
    // A fixed auto word becomes a hand entry, so the next auto scan can't put the old reading back.
    const merge = (list: { word: string; reading: string; auto?: boolean }[], items: PronunciationFix[]) => {
      const next = list.map((entry) => ({ ...entry }));
      for (const fix of items) {
        const i = next.findIndex((entry) => sameWord(entry.word, fix.word));
        if (i >= 0) next[i] = { word: next[i].word, reading: fix.reading };
        else next.push({ word: fix.word, reading: fix.reading });
      }
      return next;
    };
    const project = fixes.filter((f) => f.scope === "project");
    const shared = fixes.filter((f) => f.scope === "global");
    if (project.length) updateSettings({ pronunciation_dictionary: merge(settings.pronunciation_dictionary || [], project) });
    if (shared.length) {
      const saved = (await db.appSettings.get<{ word: string; reading: string }[]>(GLOBAL_DICTIONARY_KEY)) ?? [];
      await db.appSettings.set(GLOBAL_DICTIONARY_KEY, merge(saved, shared));
    }
  };

  // Voices: apply the edits, remove the old audio, and let the pipeline's own narration step make just the missing ones.
  const prepareVoices = async (rows: ReviewRow[]) => {
    const dir = metadata.directory_path;
    if (!dir) return;
    await applyPronunciationFixes(rows.flatMap((r) => edits[r.id]?.fixes ?? []));
    for (const row of rows) {
      const text = (edits[row.id]?.text ?? row.voice?.text ?? "").trim();
      if (row.voiceWpId && row.narration) {
        updateWaypoint(row.voiceWpId, row.narration === "arrival" ? { arrivingNarration: text } : { attractionNarration: text });
      }
    }
    await saveAfterRender();

    for (const row of rows) if (row.voice) await setAside(row.voice.audioPath);
  };

  const redoVoices = async (rows: ReviewRow[]) => {
    const dir = metadata.directory_path;
    if (!dir) return;
    await prepareVoices(rows);
    const configPath = `${dir}/job_config.json`;
    try {
      await runStage(configPath, "tts-all");
    } catch (e) {
      await settleAside(false);
      throw e;
    }
    await settleAside(true);
    try {
      await runStage(configPath, "subtitle-all");
    } catch (e) {
      console.warn("Subtitles were not rebuilt:", e);
    }
    const loaded = await autoLoadTimeline(dir);
    const next = await withNewVoiceMedia(dir, loaded, rows);
    if (next !== loaded) setTimeline(next);
  };

  // A timeline the editor saved keeps its own cues, so the redone stops' new subtitles and voice lengths are read in here.
  const withNewVoiceMedia = async (dir: string, base: TimelineData, rows: ReviewRow[]) => {
    const io = {
      probe: async (rel: string, kind: "video" | "audio") => probeDuration(convertFileSrc(await toAbsoluteProjectPath(rel, dir)), kind, 0),
      readText: async (rel: string) => readTextFile(await toAbsoluteProjectPath(rel, dir)),
    };
    const indexes = new Set(rows.map((r) => waypoints.findIndex((w) => w.id === r.voiceWpId)).filter((i) => i >= 0));
    let next = base;
    for (const index of indexes) next = (await refreshStopMedia(next, index, "voice", io)) ?? next;
    // The intro and overview voices (either file): their clips' lengths and subtitles.
    if (rows.some((r) => r.kind === "overview")) next = (await refreshRouteClip(next, "overview", "voice", io)) ?? next;
    return next;
  };

  const removeClipFiles = async (rows: ReviewRow[]) => {
    const dir = metadata.directory_path;
    for (const row of rows) {
      const stale = [row.filePath, row.filePath.replace("_subtitled", ""), row.filePath.replace(/\.mp4$/i, ".src.json"), row.filePath.replace(/\.mp4$/i, ".orig.wav")];
      for (const path of stale) await setAside(path);
    }
    if (dir) {
      for (const manifest of [
        await join(dir, "assets", "video", "route", ".render_manifest.json"),
        await join(dir, "assets", "video", ".render_manifest.json"),
        await join(dir, "video", ".render_manifest.json"),
      ]) await setAside(manifest);
    }
  };

  // Video clips: remove them so the next run makes them again, then go where the clip can be changed.
  const redoVideos = async (rows: ReviewRow[]) => {
    audioRef.current?.pause();
    const dir = metadata.directory_path;

    if (hardwareSpec.isHighSpec) {
      showToast(t`Opening the timeline editor so you can change the clip by hand.`, "info");
      updateSettings({ quick_export: false });
      await saveProject();
      if (dir) await autoLoadTimeline(dir);
      setIsRendering(false);
      setEditorMode("timeline");
      return;
    }

    await removeClipFiles(rows);

    const ids = rows.map((r) => r.wpId).filter((id): id is string => !!id);
    const first = ids[0] ?? waypoints[0]?.id ?? null;
    if (first) setActiveWaypointId(first);
    setMarkedWaypointIds((prev) => Array.from(new Set([...prev, ...ids])));
    setEditorMode("map");
    setIsRenderCollapsed(true);
    setGenerationSessionInfo({
      waypointId: first || undefined,
      activeLeg: rows.map((r) => r.title).join(", "),
      message: t`lowSpecGenSessionMessage`,
    });
    const count = rows.length;
    showToast(t`${count} clips are ready to be redone. Change their photo, script or route, then choose Resume Generation.`, "warning");
  };

  // Voices and clips redone while the user keeps working: the old files go, then the pipeline's own checkpoints make just the missing ones.
  const startBackgroundRun = (label: string) => {
    setBackgroundLabel(label);
    setIsBackgroundRender(true);
    setIsRenderCollapsed(true);
    setStep("generating");
    setProgress(0);
    setStatus("processing");
    setElapsedSeconds(0);
    setPipelineLog(emptyPipelineLog());
    setRenderAttempt((prev) => prev + 1);
  };

  const watchPreview = async () => {
    if (metadata.directory_path) await autoLoadTimeline(metadata.directory_path);
    previewRun.current = true;
    setIsBackgroundRender(true);
    setIsRenderCollapsed(true);
    setEditorMode("timeline");
  };

  const finishBackgroundRun = async () => {
    const dir = metadata.directory_path;
    const now = live.current;
    let kept = false;
    if (dir) kept = (await loadAfterRender(dir)).customized === true;
    await buildReviewRows();
    setStep("verifying");
    setStatus("success");
    if (!now.collapsed) setIsBackgroundRender(false);
    showToast(kept ? t`The redone clips are ready. Your timeline edits were kept.` : t`The redone clips are ready to check.`, "success");
    if (now.warned) showToast(t`Something was left out. Check the warnings on the review screen.`, "warning");
  };

  // The pipeline rewrote timeline.json. A timeline the user edited is merged with it and written back, or the export
  // (which reads the file) would use the pipeline's order.
  const loadAfterRender = async (dir: string) => {
    const loaded = await autoLoadTimeline(dir);
    const { settings: latest } = live.current;
    if (loaded.customized && !(await saveTimelineManifest(dir, metadata.project_name, loaded, latest.caption_style, exportOptionsFrom(latest)))) {
      throw new Error(t`Could not save the timeline`);
    }
    return loaded;
  };

  const redoInTheBackground = async (voiceRows: ReviewRow[], videoRows: ReviewRow[]) => {
    audioRef.current?.pause();
    if (voiceRows.length) await prepareVoices(voiceRows);
    if (videoRows.length) await removeClipFiles(videoRows);
    const voices = voiceRows.length;
    const clips = videoRows.length;
    const parts = [voices ? (voices === 1 ? t`1 voice` : t`${voices} voices`) : "", clips ? (clips === 1 ? t`1 clip` : t`${clips} clips`) : ""];
    setSelection({});
    setEdits({});
    setEditorMode("timeline");
    startBackgroundRun(parts.filter(Boolean).join(", "));
    showToast(t`Redoing in the background. You can keep working in the timeline editor.`, "info");
  };

  const handleRedo = async () => {
    const voiceRows = reviewRows.filter((r) => selection[r.id]?.voice && r.voice);
    const videoRows = reviewRows.filter((r) => selection[r.id]?.video);
    if (!voiceRows.length && !videoRows.length) return;
    setIsRedoing(true);
    try {
      if (redoInBackground) {
        await redoInTheBackground(voiceRows, videoRows);
        return;
      }
      if (voiceRows.length) {
        showToast(t`Making the new voice. The first one can take a while.`, "info");
        await redoVoices(voiceRows);
        showToast(t`The voice is ready. Listen to check it.`, "success");
      }
      if (videoRows.length) {
        await redoVideos(videoRows);
      } else {
        await buildReviewRows();
      }
      setSelection({});
      setEdits({});
    } catch (err: any) {
      console.error("Redo failed:", err);
      showToast(t`Could not redo that: ${err?.message ?? err}`, "error");
    } finally {
      setIsRedoing(false);
    }
  };

  // Stitch videos together and export automatically
  const handleStitchAndExport = async (isQuickExport = false) => {
    setStep("exporting");
    setStatus("processing");
    if (audioRef.current) audioRef.current.pause();

    try {
      showToast(
        isQuickExport ? t`quickExportToastMsg1` : t`quickExportToastMsg2`,
        "info",
      );

      setExportWarnings([]);
      const unlisten = await listen<string>("export-warning", (e) => setExportWarnings((list) => addWarning(list, e.payload)));
      // An untouched timeline.json is exported as the pipeline wrote it; only one the user edited is re-saved first.
      if (metadata.directory_path) await loadAfterRender(metadata.directory_path);
      const outputPath = await nextExportPath(metadata.directory_path ?? "", metadata.project_name).catch(() => undefined);
      const exported = await call("export_video", {
        projectDir: metadata.directory_path,
        outputPath,
      }).finally(unlisten);

      // Play success chime
      try {
        const AudioCtx =
          window.AudioContext || (window as any).webkitAudioContext;
        const ctx = new AudioCtx();
        const playNote = (
          freq: number,
          startTime: number,
          duration: number,
        ) => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = "sine";
          osc.frequency.setValueAtTime(freq, ctx.currentTime);
          gain.gain.setValueAtTime(0, startTime);
          gain.gain.linearRampToValueAtTime(0.3, startTime + 0.05);
          gain.gain.exponentialRampToValueAtTime(0.001, startTime + duration);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(startTime);
          osc.stop(startTime + duration);
        };
        playNote(523.25, ctx.currentTime, 0.4);
        playNote(659.25, ctx.currentTime + 0.15, 0.6);
      } catch (e) {
        console.warn("Audio chime failed:", e);
      }

      setIsQuickExportDone(isQuickExport);
      setExportedVideoPath(exported || null);
      setStep("finished");
      setStatus("success");
      showToast(t`exportSuccessToastMsg`, "success");
    } catch (err: any) {
      console.error("Stitching / export failed:", err);
      setStatus("error");
      showToast(t`Export failed: ${err?.message || err}`, "error");
    }
  };

  // Resume generation session after user finishes editing in MapEditor
  const handleResumeGeneration = async () => {
    if (routeState(routeSegments).pending) return showToast(t`Routes are still being calculated. Try again in a moment.`, "info");
    // 1. Invalidate cached outputs for marked waypoints
    if (metadata.directory_path && markedWaypointIds.length > 0) {
      for (const wpId of markedWaypointIds) {
        const wpIdx = waypoints.findIndex((w) => w.id === wpId);
        if (wpIdx >= 0) {
          const prefix = `02_waypoint_${String(wpIdx + 1).padStart(2, "0")}_`;
          const routeVideoDir = await join(
            metadata.directory_path,
            "assets",
            "video",
            "route",
          );
          if (await exists(routeVideoDir)) {
            try {
              const entries = await readDir(routeVideoDir);
              for (const entry of entries) {
                if (entry.name && entry.name.startsWith(prefix) && !entry.name.endsWith(".old")) {
                  await setAside(await join(routeVideoDir, entry.name));
                }
              }
            } catch (e) {
              console.warn("Could not invalidate video files:", e);
            }
          }
          const manifestPath = await join(
            routeVideoDir,
            ".render_manifest.json",
          );
          await setAside(manifestPath);
        }
      }
    }

    // 2. Save project configuration before restarting render
    await saveProject();

    setIsRenderCollapsed(false);
    setGenerationSessionInfo(null);
    setStep("generating");
    setProgress(0);
    setStatus("processing");
    setPipelineLog(emptyPipelineLog());
    setRenderAttempt((prev) => prev + 1);
  };

  // Open output folder in OS file explorer
  const handleOpenExplorer = async (target?: string | null) => {
    const path = target || metadata.directory_path;
    if (!path) return;
    try {
      await call("open_in_explorer", { path });
    } catch (e) {
      console.warn("open_in_explorer failed:", e);
    }
  };

  const handleCancel = async () => {
    setStatus("cancelling");
    pushSystemLog(t`Sending cancellation signal to backend...`);

    try {
      const result = await call("cancel_render");
      if (result === "No active process to cancel") {
        setIsRendering(false);
        setIsRenderCollapsed(false);
      }
    } catch (err) {
      console.warn("Cancellation invoke failed:", err);
      setIsRendering(false);
      setIsRenderCollapsed(false);
    }
  };

  // Start the same render over (the Retry buttons).
  const restart = () => {
    setStatus("processing");
    setStep("generating");
    setProgress(0);
    setPipelineLog(emptyPipelineLog());
    setRenderAttempt((attempt) => attempt + 1);
  };

  return {
    activeAudioId, autoLoadTimeline, backgroundLabel, currentView, edits, elapsedSeconds, exportedVideoPath, exportWarnings,
    generationSessionInfo, handleCancel, handleOpenExplorer, handlePlay, handleRedo, handleResumeGeneration,
    handleStitchAndExport, hardwareSpec, isBackgroundRender, isLogOpen, isQuickExportDone, isRedoing,
    isRenderCollapsed, isRendering, live, metadata, pickedClips, pickedVoices, pipelineLog, previewRun, progress,
    redoInBackground, restart, reviewRows, selection, setEditorMode, setEdits, setIsBackgroundRender, setIsLogOpen,
    setIsRenderCollapsed, setIsRendering, setRedoInBackground, setSelection, settings, stageText, status, step,
    timeline, watchPreview,
  };
}

export type RenderSession = ReturnType<typeof useRenderSession>;
