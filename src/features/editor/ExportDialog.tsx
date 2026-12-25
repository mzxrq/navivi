import { useEffect, useRef, useState } from "react";
import { listen } from "@tauri-apps/api/event";
import { dirname } from "@tauri-apps/api/path";
import { save } from "@tauri-apps/plugin-dialog";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { AlertTriangle, CheckCircle, Clock, EyeOff, Folder, Loader2 } from "../../components/ui/icons";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { Segmented } from "../../components/ui/Segmented";
import { Switch } from "../../components/ui/Switch";
import { useWorkspace } from "../../hooks/useWorkspace";
import { saveTimelineManifest } from "../../services/fileSystem";
import { collectCredits } from "../../utils/photoCredits";
import { useUI } from "../../hooks/useUI";
import { chapterList } from "./chapters";
import { EXPORT_DIR_KEY, nextExportPath, withMp4 } from "./exportPath";
import { exportOptionsFrom, isHeard, isSong, isVoice, layout, placedCues, placedSounds, TimelineData } from "./model";
import { formatTime } from "./player";
import { call } from "../../services/backend";
import { playChime } from "../../utils/chime";
import { addWarning, RenderWarning } from "../../utils/pipelineLog";
import { RenderWarnings } from "../../components/ui/render/RenderWarnings";
import { stopRecording, useStopRegen } from "../../hooks/useStopRegen";
import { background, finishWork, holdWork, relisted, stopWork, useBackground } from "../../hooks/useBackgroundWork";
import { stageText } from "./BackgroundStatus";
import { askLiveWalks } from "./live/useLiveWalks";
import { currentWalks, type LiveWalk } from "./live/livePage";
import { exportSteps, fullSteps } from "./exportPlan";
import { fullRender, type FullProgress } from "../../services/fullRender";
import { newRun, secondsOf as together, type Run } from "../../services/progress";
import { estimateFor, fetchRenderEstimate, formatDuration, isMeasured, type RenderEstimate } from "../../services/renderEstimate";
import { routeState } from "../../utils/routeState";

/** What a stage of the one-go run counts, in the words of the background work. The route's own counts are of frames, tiles and walks in turn. */
const PART_OF_STAGE: Record<string, string> = { narration: "voice", attractions: "clip" };

interface ExportDialogProps {
  timeline: TimelineData;
  walks: LiveWalk[];
  projectDir: string;
  projectName: string;
  onClose: () => void;
  again?: boolean; // a page-layout project: all of it, whatever is ready
}

export function ExportDialog({ timeline, walks, projectDir, projectName, onClose, again }: ExportDialogProps) {
  const { settings, waypoints, routeSegments, updateSettings, saveProject, autoLoadTimeline, adoptRenderedOverview } = useWorkspace();
  const { recordWalks } = useStopRegen();
  const [recording, setRecording] = useState<{ n: number; total: number } | null>(null);
  const { showToast, setIsRendering } = useUI();
  const photoCredits = collectCredits(waypoints);
  const chapters = chapterList(timeline, waypoints.map((w) => w.name), { intro: t`Intro`, overview: t`Route overview` });
  const copyChapters = () =>
    navigator.clipboard.writeText(chapters).then(
      () => showToast(t`Chapters copied`, "success"),
      (e) => showToast(t`Could not copy: ${String(e)}`, "error"),
    );
  const [phase, setPhase] = useState<"ready" | "working" | "done" | "error">("ready");
  const [output, setOutput] = useState("");
  const [error, setError] = useState("");
  const round = useRef<Run | null>(null);
  const [toRecord, setToRecord] = useState<number[] | null>(null); // the walks left to record, once that is known
  const planned = useRef(new Set<number>()); // until then: every walk this export was seen to need
  const [warnings, setWarnings] = useState<RenderWarning[]>([]);
  const secondsOf = useRef<Record<string, number>>({});
  const newest = useRef(timeline);
  newest.current = timeline;
  const saveNow = useRef(saveProject); // making the missing parts can take minutes, and changes the project
  saveNow.current = saveProject;
  const release = useRef<(() => void) | null>(null);
  const [finishing, setFinishing] = useState(false);
  const work = useBackground();
  const { stage } = work;
  secondsOf.current = work.recordSeconds;
  const startedAt = useRef(0);
  const stopped = useRef(false);
  const [now, setNow] = useState(0);
  const { placed, total } = layout(timeline);
  const [target, setTarget] = useState("");
  useEffect(() => {
    nextExportPath(projectDir, projectName).then(setTarget).catch(() => undefined); // no path: the exporter uses its own default
  }, [projectDir, projectName]);
  const chooseTarget = async () => {
    try {
      const picked = await save({ defaultPath: target || undefined, filters: [{ name: "MP4", extensions: ["mp4"] }] });
      if (!picked) return;
      setTarget(withMp4(picked));
      localStorage.setItem(EXPORT_DIR_KEY, await dirname(picked));
    } catch (e) {
      showToast(String(e), "error");
    }
  };
  const resolution = settings.default_export_resolution ?? "1080p";
  const options = exportOptionsFrom(settings);
  const burn = settings.export_burn_subtitles ?? true;
  const fpsChoices = [...new Set([24, 30, 60, options.fps ?? 30])].sort((a, b) => a - b);
  const songs = placedSounds(timeline, placed).filter((s) => isSong(s) && isHeard(timeline, s));
  const musicCredits = [...new Set(songs.flatMap((s) => s.credit ?? []))].join(" · ");
  const narrated = placedSounds(timeline, placed).filter((s) => isVoice(s) && isHeard(timeline, s)).length;
  const lines = placedCues(timeline, placed).length;

  const inOneGo = work.pageLayout;
  const [update, setUpdate] = useState(false);
  const asIs = !again && !update && timeline.segments.length > 0; // remaking merges into the timeline, which can replace what the user wrote
  const [asked, setAsked] = useState<RenderEstimate | null>(null);
  const [full, setFull] = useState<FullProgress | "over" | null>(null);
  const cancelFull = useRef<(() => void) | null>(null);
  useEffect(() => {
    if (!inOneGo) return;
    let gone = false;
    setAsked(null);
    const id = window.setTimeout(async () => {
      await saveNow.current(); // Python reads the size from the file
      const reply = await fetchRenderEstimate(projectDir);
      if (!gone) setAsked(reply);
    }, 150);
    return () => {
      gone = true;
      clearTimeout(id);
    };
  }, [inOneGo, projectDir, resolution]);
  const estimate = asked && estimateFor(asked, again ? "all" : []);

  const working = phase === "working";
  const parts = working ? work.left : work.toExport;
  const unlisted = !working && !inOneGo && work.unlisted;
  const legs = (working && toRecord) || [...walks.filter((w) => !w.recorded).map((w) => w.leg), ...(working ? planned.current : [])];
  const stages = fullSteps(estimate?.stages ?? {});
  const stageNow = full === "over" || asIs ? stages.length - 1 : Math.max(0, stages.findIndex((s) => s.id === full?.stage));
  const steps = inOneGo ? stages.slice(working || asIs ? stageNow : 0) : exportSteps(parts, legs.map((leg) => ({ leg, recorded: false })), work, resolution, total);
  const secondsOfStage = useRef<Record<string, number>>({});
  secondsOfStage.current = Object.fromEntries(stages.map((s) => [s.id, s.seconds]));
  const known = inOneGo ? !!estimate : !!work.exportRates;
  const rough = inOneGo ? !!estimate && !isMeasured(estimate) : !work.measured;
  if (working && !toRecord) for (const { id } of steps) if (id.startsWith("record:")) planned.current.add(Number(id.slice(7)));
  const { percent, left } = (working && round.current?.at(steps)) || { percent: 0, left: 0 };
  const time = formatDuration(together(steps));
  const silent = settings.skip_rich_media ? [] : waypoints.filter((w) => !w.skipAssetGeneration && !w.isStub && !w.arrivingNarration?.trim() && !w.attractionNarration?.trim());

  /** Everything a page-layout project lacks, made in one go; the timeline with it. */
  const makeInOneGo = async (mine: Run) => {
    release.current = holdWork();
    await saveNow.current();
    goOn();
    if (asIs) {
      setFull("over");
      return newest.current;
    }
    let stage = "";
    const { done, cancel } = fullRender(projectDir, {
      force: again,
      onProgress: (p) => {
        if (p.stage !== stage) {
          mine.end(true);
          stage = p.stage;
          mine.start({ id: stage, seconds: secondsOfStage.current[stage] ?? 0 });
        }
        setFull(p);
        setWarnings(p.warnings);
      },
    });
    cancelFull.current = cancel;
    try {
      await done.finally(() => adoptRenderedOverview(projectDir)); // the script it wrote, also when it ended early
    } finally {
      cancelFull.current = null;
    }
    mine.end(true);
    setFull("over");
    return autoLoadTimeline(projectDir);
  };

  /** The missing parts and the walks to record; the timeline with them. */
  const makeParts = async (mine: Run) => {
    setFinishing(true);
    await finishWork(mine).finally(() => setFinishing(false));
    if (background().pageLayout) return makeInOneGo(mine); // not known yet at the click
    release.current = holdWork();
    // A line color changed since a walk was recorded: the live map shows it already, its video is made again now.
    await saveNow.current();
    const legs = currentWalks(await askLiveWalks(projectDir), newest.current.segments, waypoints).filter((w) => !w.recorded).map((w) => w.leg);
    goOn();
    setToRecord(legs);
    if (legs.length) await recordWalks(legs, (done, total) => {
      goOn();
      mine.end(true);
      mine.start({ id: `record:${legs[done]}`, seconds: secondsOf.current[legs[done]] ?? 0 });
      setToRecord(legs.slice(done));
      setRecording({ n: done + 1, total });
    });
    goOn();
    mine.end(true);
    setToRecord([]);
    setRecording(null);
    return legs.length ? relisted() : newest.current; // a recorded walk's info boxes are no longer its live ones
  };

  const goOn = () => {
    if (stopped.current) throw new Error("Process was cancelled");
  };

  const run = async () => {
    const routes = routeState(routeSegments);
    if (routes.pending) return showToast(t`Routes are still being calculated. Try again in a moment.`, "info");
    const { failed } = routes;
    if (failed) showToast(t`No route was found for ${failed} leg(s). They are drawn as straight lines.`, "warning");
    const mine = (round.current = newRun());
    planned.current = new Set();
    setToRecord(null);
    setPhase("working");
    setIsRendering(true);
    startedAt.current = Date.now();
    setNow(startedAt.current);
    stopped.current = false;
    let unlisten: (() => void) | undefined;
    let unwarn: (() => void) | undefined;
    setFull(null);
    setWarnings([]);
    try {
      // The progress bar is a nicety: if registering for it fails the export still runs, without one (and the dialog is not stuck).
      unlisten = await listen<number>("export-progress", (e) => (mine.share(e.payload / 100), setNow(Date.now()))).catch(() => undefined);
      unwarn = await listen<string>("export-warning", (e) => setWarnings((list) => addWarning(list, e.payload))).catch(() => undefined);
      const latest = inOneGo ? await makeInOneGo(mine) : await makeParts(mine);
      mine.start({ id: "export", seconds: 0 });
      if (!(await saveTimelineManifest(projectDir, projectName, latest, settings.caption_style ?? {}, options))) throw new Error(t`Could not save the timeline`);
      goOn(); // from here on Stop ends the export's own process
      setOutput(await call("export_video", { projectDir, outputPath: target || undefined }));
      setPhase("done");
      playChime();
    } catch (e: any) {
      if (stopped.current) {
        setPhase("ready");
      } else {
        setError(String(e?.message ?? e));
        setPhase("error");
      }
    } finally {
      setIsRendering(false);
      setRecording(null);
      release.current?.();
      release.current = null;
      unlisten?.();
      unwarn?.();
    }
  };

  // Ends the export's Python process (and ffmpeg, Chromium with it); the call then comes back as cancelled.
  const stop = () => {
    stopped.current = true;
    if (cancelFull.current) cancelFull.current();
    else if (finishing) stopWork();
    else if (recording) stopRecording();
    else call("cancel_export").catch(() => undefined);
  };

  useEffect(() => {
    if (phase !== "working") return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [phase]);

  const elapsed = Math.max(0, (now - startedAt.current) / 1000);

  const reveal = () => call("open_in_explorer", { path: output || projectDir }).catch(() => undefined);

  const facts = [
    [t`Length`, formatTime(total, false)],
    [t`Clips`, String(timeline.segments.length)],
    [t`Narration`, narrated ? t`${narrated} clips` : t`None`],
    [t`Subtitles`, lines ? burn ? t`${lines} lines, burned in` : t`${lines} lines, not burned in` : t`None`],
    [t`Music`, [...new Set(songs.map((s) => s.label))].join(", ") || t`None`],
  ];

  return (
    <Dialog
      width="w-[420px]"
      title={phase === "done" ? <Trans>Video exported</Trans> : <Trans>Export video</Trans>}
      subtitle={projectName}
      onClose={() => phase !== "working" && onClose()}
      footer={
        phase === "done" ? (
          <>
            <button className={dialogButton.secondary} onClick={reveal}>
              <Trans>Show video</Trans>
            </button>
            <button className={dialogButton.primary} onClick={onClose}>
              <Trans>Done</Trans>
            </button>
          </>
        ) : (
          <>
            <button className={dialogButton.secondary} onClick={phase === "working" ? stop : onClose}>
              {phase === "working" ? <Trans>Stop export</Trans> : <Trans>Cancel</Trans>}
            </button>
            <button className={dialogButton.primary} disabled={working || !projectDir} onClick={run}>
              {phase === "error" || unlisted ? <Trans>Try again</Trans> : <Trans>Export</Trans>}
            </button>
          </>
        )
      }
    >
      {phase === "done" ? (
        <div className="flex flex-col items-center gap-2 py-4 text-center">
          <CheckCircle className="w-9 h-9 text-emerald-500" />
          <p className="text-[12px] text-zinc-500 break-all">{output}</p>
          <RenderWarnings warnings={warnings} />
          <button type="button" onClick={reveal} className="flex items-center gap-1.5 text-[12px] text-navi hover:brightness-110">
            <Folder className="w-3.5 h-3.5" /> <Trans>Open folder</Trans>
          </button>
        </div>
      ) : (
        <>
          {timeline.segments.length > 0 && (
          <dl className="rounded-xl border border-zinc-200 dark:border-white/10 divide-y divide-zinc-100 dark:divide-white/5">
            {facts.map(([k, v]) => (
              <div key={k} className="flex items-center justify-between px-3 h-9 text-[13px]">
                <dt className="text-zinc-500">{k}</dt>
                <dd className="text-zinc-800 dark:text-zinc-200 tabular-nums truncate ml-4">{v}</dd>
              </div>
            ))}
          </dl>
          )}
          {!working && !unlisted && (
            <div className="mt-3 text-[12px] leading-snug text-zinc-500 dark:text-zinc-400">
              <p className="flex items-center gap-1.5 tabular-nums">
                <Clock className="w-3.5 h-3.5 shrink-0" />
                {known ? t`Exporting this video takes about ${time}` : t`Estimating…`}
              </p>
              {known && rough && (
                <p className="mt-1 text-[11px]"><Trans>Rough estimate from this PC's hardware. It becomes accurate after your first render.</Trans></p>
              )}
            </div>
          )}
          {!working && !!timeline.off?.length && (
            <p className="mt-3 flex items-center gap-1.5 text-[12px] text-zinc-500 dark:text-zinc-400">
              <EyeOff className="w-3.5 h-3.5 shrink-0" /> <Trans>Hidden and muted lanes are left out of the video.</Trans>
            </p>
          )}
          {!working && silent.length > 0 && (
            <div className="mt-3 flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-[12px] leading-snug text-amber-700 dark:text-amber-400">
              <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
              <span>
                {silent.length === 1 ? t`1 stop has no narration and will be silent` : t`${silent.length} stops have no narration and will be silent`}
                {": "}
                {silent.slice(0, 3).map((w) => w.name || t`Untitled`).join(", ")}
                {silent.length > 3 ? "…" : ""}
              </span>
            </div>
          )}
          {!working && (
          <div className="mt-3 space-y-2.5">
            {inOneGo && !again && timeline.segments.length > 0 && (
              <div>
                <OptionRow label={t`Update from the map first`}>
                  <Switch checked={update} onChange={setUpdate} label={t`Update from the map first`} />
                </OptionRow>
                <p className="mt-1 text-[11px] leading-snug text-zinc-400">
                  {update ? t`Parts you changed on the map are made again. Their subtitles and titles can be replaced.` : t`The video is exported exactly as the timeline shows it.`}
                </p>
              </div>
            )}
            <div>
              <OptionRow label={t`Save as`}>
                <button type="button" onClick={chooseTarget} className="h-8 px-3.5 rounded-lg text-[13px] font-medium text-navi hover:bg-raised transition-colors">
                  <Trans>Select Path</Trans>
                </button>
              </OptionRow>
              <p className="mt-1 text-[11px] leading-snug text-zinc-400 break-all select-text">{target}</p>
            </div>
            <OptionRow label={t`Size`}>
              <Segmented
                compact
                className="w-52"
                value={resolution}
                onChange={(v) => updateSettings({ default_export_resolution: v })}
                options={[
                  { id: "720p", label: "720p" },
                  { id: "1080p", label: "1080p" },
                  { id: "1440p", label: "1440p" },
                  { id: "4k", label: "4K" },
                ]}
              />
            </OptionRow>
            {(resolution === "1440p" || resolution === "4k") && (
              <p className="text-[11px] leading-snug text-zinc-400">
                <Trans>The clips are drawn at 1080p, so a larger size enlarges them: the file is bigger, not sharper.</Trans>
              </p>
            )}
            <OptionRow label={t`Frame rate`}>
              <Segmented
                compact
                className="w-40"
                value={String(options.fps ?? 30)}
                onChange={(v) => updateSettings({ export_fps: Number(v) })}
                options={fpsChoices.map((n) => ({ id: String(n), label: String(n) }))}
              />
            </OptionRow>
            <OptionRow label={t`Burn subtitles into the video`}>
              <Switch checked={burn} onChange={(v) => updateSettings({ export_burn_subtitles: v })} label={t`Burn subtitles into the video`} />
            </OptionRow>
            <OptionRow label={t`Also save subtitles as .srt`}>
              <Switch
                checked={!!settings.export_save_srt}
                onChange={(v) => updateSettings({ export_save_srt: v })}
                label={t`Also save subtitles as .srt`}
              />
            </OptionRow>
          </div>
          )}
          {musicCredits && (
            <p className="mt-3 text-[11px] leading-snug text-zinc-400 select-text">
              <Trans>Music credit, to include where you publish the video:</Trans> {musicCredits}
            </p>
          )}
          {photoCredits.length > 0 && (
            <div className="mt-3 text-[11px] leading-snug text-zinc-400 select-text">
              <p>
                <Trans>Photo credits (Wikimedia Commons), to include where you publish the video:</Trans>
              </p>
              <ul className="mt-1 space-y-0.5 max-h-24 overflow-y-auto custom-scrollbar">
                {photoCredits.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </div>
          )}
          {phase === "working" && (
            <div className="mt-3">
              <div className="flex items-center justify-between text-[12px] text-zinc-500">
                <span className="flex items-center gap-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> {recording ? stageText({ kind: "walk", done: recording.n, total: recording.total }) : inOneGo && full !== "over" ? stageText({ kind: (full?.total && PART_OF_STAGE[full.stage]) || "", done: full?.done ?? 0, total: full?.total ?? 0 }) : finishing ? (stage ? stageText(stage) : t`Generating`) : <Trans>Stitching clips, narration and subtitles.</Trans>}
                </span>
                <span className="tabular-nums">{percent}%</span>
              </div>
              <div
                className="mt-2 h-1.5 rounded-full bg-zinc-200 dark:bg-white/10 overflow-hidden"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={percent}
              >
                <div className="h-full bg-navi transition-[width] duration-300" style={{ width: `${percent}%` }} />
              </div>
              <div className="mt-1.5 flex items-center justify-between text-[11px] text-zinc-400 tabular-nums">
                <span>{t`${formatTime(elapsed, false)} elapsed`}</span>
                <span>{left ? t`About ${formatTime(left, false)} left` : t`Estimating time left…`}</span>
              </div>
            </div>
          )}
          {(phase === "error" || unlisted) && <p className="mt-3 max-h-32 overflow-y-auto text-[12px] text-red-500 whitespace-pre-wrap break-words">{(phase === "error" && error) || unlisted}</p>}
        </>
      )}
      {chapters && phase !== "working" && (
        <button type="button" onClick={copyChapters} title={t`One line per stop, to paste into a YouTube description`} className="mt-3 mx-auto block text-[12px] text-navi hover:brightness-110">
          <Trans>Copy chapters</Trans>
        </button>
      )}
    </Dialog>
  );
}

function OptionRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 text-[13px]">
      <span className="text-zinc-700 dark:text-zinc-300">{label}</span>
      {children}
    </div>
  );
}
