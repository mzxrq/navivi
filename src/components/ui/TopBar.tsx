import { useEffect, useState } from "react";
import { i18n } from "@lingui/core";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useAiReady } from "../../hooks/useAiReady";
import { useAssistant } from "../../hooks/useAssistant";
import { generateAll, useBackground, useWorkProgress } from "../../hooks/useBackgroundWork";
import { useUI } from "../../hooks/useUI";
import { useWorkspace } from "../../hooks/useWorkspace";
import { emitAppEvent } from "../../utils/appEvents";
import { accentPill, focusRing, mutedText, panelPill, roundButton } from "./frame";
import { Clapperboard, Film, Map, Pause, Play, Redo2, Route, Settings, Sparkles, Undo2 } from "./icons";
import { Tip } from "./Tip";

export function savedLabel(savedAt: number | null, isDirty: boolean, now: number): string {
  if (isDirty) return t`Unsaved`;
  if (savedAt === null) return t`Saved`;
  const n = Math.floor((now - savedAt) / 60_000);
  if (n < 1) return t`Saved just now`;
  if (n < 60) return t`Saved ${n} min ago`;
  const sameDay = new Date(savedAt).toDateString() === new Date(now).toDateString();
  const time = new Date(savedAt).toLocaleString(i18n.locale, { hour: "numeric", minute: "2-digit", ...(sameDay ? {} : { month: "numeric", day: "numeric" }) });
  return t`Saved at ${time}`;
}

function Saved() {
  const { savedAt, isDirty } = useWorkspace();
  const [, tick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => tick((n) => n + 1), 30_000);
    return () => clearInterval(id);
  }, []);
  return <p className={`truncate text-xs ${mutedText}`}>{savedLabel(savedAt, isDirty, Date.now())}</p>;
}

/** Makes everything the video lacks; while it works it shows how far that is, and pauses it. */
function GenerateButton({ nothing }: { nothing: boolean }) {
  const work = useBackground();
  const progress = useWorkProgress();
  const { isDirty } = useWorkspace();
  const { isRendering } = useUI();
  if (work.pageLayout) return null;
  const paused = work.paused && (!!work.stage || work.left.length > 0); // the part being made is finished first
  const ready = work.jobs.length > 0 && !work.toExport.length && !isDirty;
  const [label, Icon, run] = paused ? ([t`Resume`, Play, work.resume] as const)
    : work.stage ? ([t`Pause`, Pause, work.pause] as const)
    : ([ready ? t`Everything is ready` : t`Generate assets`, Clapperboard, generateAll] as const);
  return (
    <button type="button" disabled={nothing || isRendering || (ready && !work.stage)} onClick={() => run()} aria-label={label} className={`${panelPill} group/tool relative h-10 whitespace-nowrap px-4 text-sm tabular-nums max-[1180px]:px-3`}>
      <Icon className="size-4" />
      {work.stage ? <span>{progress?.percent ?? 0}%</span> : <span className="max-[1180px]:hidden">{paused ? label : t`Generate assets`}</span>}
      <Tip label={label} align="end" />
    </button>
  );
}

/** The editor's bar under the window strip; on a low window it is in the strip's own row. */
export function TopBar() {
  const { editorMode, setEditorMode, setExportOpen, setShowAppSettings, isRendering } = useUI();
  const { metadata, waypoints, timeline, undoMap, redoMap, canUndoMap, canRedoMap, undoTimeline, redoTimeline, canUndoTimeline, canRedoTimeline } = useWorkspace();
  const { panelOpen, setPanelOpen } = useAssistant();
  const aiReady = useAiReady();
  const { pageLayout } = useBackground();
  const onMap = editorMode === "map";
  const nothing = !waypoints.length && (onMap || (!timeline.segments.length && !pageLayout));
  const steps = [
    { label: t`Undo`, kbd: "Ctrl+Z", icon: Undo2, can: onMap ? canUndoMap : canUndoTimeline, run: onMap ? undoMap : undoTimeline },
    { label: t`Redo`, kbd: "Ctrl+Y", icon: Redo2, can: onMap ? canRedoMap : canRedoTimeline, run: onMap ? redoMap : redoTimeline },
  ];
  const views = [
    { id: "map", icon: Map, label: t`Map` },
    { id: "timeline", icon: Film, label: t`Video` },
  ] as const;

  return (
    <header data-tauri-drag-region className="grid h-12 shrink-0 select-none grid-cols-[minmax(0,1fr)_auto_minmax(max-content,1fr)] items-center gap-3 px-4 short:pl-13 short:pr-30">
      <div data-tauri-drag-region className="flex min-w-0 items-center gap-3">
        <button type="button" disabled={isRendering} onClick={() => emitAppEvent("back-to-projects")} aria-label={t`Back to projects`} className={`${accentPill} group/tool relative size-12`}>
          <Route className="size-5" />
          <Tip label={t`Back to projects`} align="start" />
        </button>
        <div className="pointer-events-none min-w-0">
          <h1 className="truncate text-base font-bold text-zinc-900 dark:text-zinc-100">{metadata.project_name}</h1>
          <Saved />
        </div>
      </div>

      <div role="tablist" aria-label={t`Editor view`} className="flex gap-1 rounded-full bg-panel p-1">
        {views.map(({ id, icon: Icon, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={editorMode === id}
            disabled={isRendering}
            onClick={() => setEditorMode(id)}
            className={`flex h-10 items-center gap-2 rounded-full px-6 text-sm transition disabled:opacity-50 max-[1180px]:px-4 ${focusRing} ${editorMode === id ? "bg-raised font-bold text-zinc-900 dark:text-zinc-100" : `font-medium hover:text-zinc-900 dark:hover:text-zinc-100 ${mutedText}`}`}
          >
            <Icon className="size-4" /> {label}
          </button>
        ))}
      </div>

      <div data-tauri-drag-region className="flex items-center justify-end gap-2">
        {steps.map(({ label, kbd, icon: Icon, can, run }) => (
          <button key={kbd} type="button" disabled={!can || isRendering} onClick={() => run()} aria-label={label} className={roundButton}>
            <Icon className="size-[18px]" />
            <Tip label={label} kbd={kbd} />
          </button>
        ))}
        {aiReady && (
          <button type="button" onClick={() => setPanelOpen(!panelOpen)} aria-label={t`Assistant`} aria-pressed={panelOpen} className={`${roundButton} ${panelOpen ? "bg-navi/15! text-navi!" : ""}`}>
            <Sparkles className="size-[18px]" />
            <Tip label={t`Assistant`} />
          </button>
        )}
        <button type="button" disabled={isRendering} onClick={() => setShowAppSettings(true)} aria-label={t`Settings`} className={`${panelPill} group/tool relative h-10 px-4 text-sm max-[1180px]:w-10 max-[1180px]:px-0`}>
          <Settings className="size-4" />
          <span className="max-[1180px]:hidden"><Trans>Settings</Trans></span>
          <span className="min-[1181px]:hidden"><Tip label={t`Settings`} align="end" /></span>
        </button>
        <GenerateButton nothing={nothing} />
        <button
          type="button"
          disabled={nothing || isRendering}
          onClick={() => {
            setEditorMode("timeline");
            setExportOpen("new");
          }}
          className={`${accentPill} h-12 whitespace-nowrap px-5 text-sm`}
        >
          <Film className="size-4" /> <Trans>Export video</Trans>
        </button>
      </div>
    </header>
  );
}
