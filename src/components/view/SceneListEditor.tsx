import { useEffect, useState } from "react";
import { join } from "@tauri-apps/api/path";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronDown, ChevronUp, Plus, X } from "../ui/icons";
import { useWorkspace } from "../../hooks/useWorkspace";
import { callSidecar } from "../../services/sidecar";

const SCENE_IDS = ["navivi.intro", "navivi.overview", "navivi.legs", "navivi.finale", "navivi.outro", "navivi.sub-course"];
const REQUIRED = ["navivi.overview", "navivi.legs"];

const sceneName = (use: string) => {
  switch (use) {
    case "navivi.intro": return t`Intro`;
    case "navivi.overview": return t`Overview map`;
    case "navivi.legs": return t`Legs`;
    case "navivi.finale": return t`Finale`;
    case "navivi.outro": return t`Outro`;
    case "navivi.sub-course": return t`Sub course`;
    default: return use;
  }
};

// A scene added back goes where it belongs in the usual order: before the first listed scene that normally follows it.
const withScene = (list: string[], use: string) => {
  const at = list.findIndex((u) => SCENE_IDS.indexOf(u) > SCENE_IDS.indexOf(use));
  return at < 0 ? [...list, use] : [...list.slice(0, at), use, ...list.slice(at)];
};

const iconButton =
  "size-7 flex items-center justify-center rounded-lg text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-200 dark:hover:bg-white/5 disabled:opacity-30 disabled:pointer-events-none transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-navi";

/** The video's parts in order (job_config `scenes`). The rules are Python's (`scene_list_check`); a list it refuses is shown with its reason and never saved. */
export function SceneListEditor() {
  const { settings, updateSettings, setIsDirty, metadata } = useWorkspace();
  const own = (settings.scenes ?? null)?.map((s) => s.use) ?? null;
  const [fallback, setFallback] = useState<string[]>([]);
  const [draft, setDraft] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dir = metadata.directory_path;
  // The default depends on these (intro / outro / finale switches), which may be edited and not saved yet.
  const switches = JSON.stringify([metadata.enable_intro, settings.enable_outro, settings.enable_finale]);

  useEffect(() => {
    if (own || !dir) return;
    let live = true;
    join(dir, "job_config.json")
      .then((job_config) => callSidecar<{ scenes: { use: string }[] }>("scene_list", { job_config, settings: { enable_intro: metadata.enable_intro, enable_outro: settings.enable_outro, enable_finale: settings.enable_finale } }))
      .then((r) => { if (live && r.success) setFallback(r.scenes.map((s) => s.use)); });
    return () => { live = false; };
  }, [own === null, dir, switches]);

  const list = draft ?? own ?? fallback;
  const available = SCENE_IDS.filter((u) => !list.includes(u));

  const change = async (next: string[]) => {
    setDraft(next);
    const r = await callSidecar("scene_list_check", { scenes: next.map((use) => ({ use })) });
    if (!r.success) return setError(r.error);
    setError(null);
    setDraft(null);
    updateSettings({ scenes: next.map((use) => ({ use })) });
    setIsDirty(true);
  };
  const move = (i: number, by: number) => {
    const next = [...list];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    change(next);
  };
  const reset = () => {
    setDraft(null);
    setError(null);
    updateSettings({ scenes: undefined });
    setIsDirty(true);
  };

  return (
    <div className="space-y-3 pt-4 border-t border-zinc-100 dark:border-white/5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-[13px] font-medium text-zinc-900 dark:text-zinc-100"><Trans>Video parts</Trans></p>
          <p className="mt-0.5 text-[12px] text-zinc-500 dark:text-zinc-400">
            <Trans>The order of the video. A part you switch off elsewhere (intro, finale, outro) stays out even when listed.</Trans>
          </p>
        </div>
        <button
          type="button"
          onClick={reset}
          disabled={!own && !draft}
          className="shrink-0 h-8 px-3 rounded-lg text-[12px] font-medium text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-200 dark:hover:bg-white/5 disabled:opacity-40 disabled:pointer-events-none transition-colors"
        >
          <Trans>Reset to default</Trans>
        </button>
      </div>
      <ol className="space-y-1">
        {list.map((use, i) => (
          <li key={use} className="flex items-center gap-1 h-9 pl-3 pr-1 rounded-lg border border-zinc-200 dark:border-white/10">
            <span className="flex-1 text-[13px] text-zinc-900 dark:text-zinc-100">{sceneName(use)}</span>
            <button type="button" className={iconButton} disabled={i === 0} onClick={() => move(i, -1)} aria-label={t`Move ${sceneName(use)} up`}>
              <ChevronUp size={15} />
            </button>
            <button type="button" className={iconButton} disabled={i === list.length - 1} onClick={() => move(i, 1)} aria-label={t`Move ${sceneName(use)} down`}>
              <ChevronDown size={15} />
            </button>
            <button type="button" className={iconButton} disabled={REQUIRED.includes(use)} onClick={() => change(list.filter((u) => u !== use))} aria-label={t`Remove ${sceneName(use)}`}>
              <X size={15} />
            </button>
          </li>
        ))}
      </ol>
      {available.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {available.map((use) => (
            <button
              key={use}
              type="button"
              onClick={() => change(withScene(list, use))}
              className="h-7 px-2.5 flex items-center gap-1 rounded-lg border border-dashed border-zinc-300 dark:border-white/15 text-[12px] text-zinc-600 dark:text-zinc-300 hover:bg-zinc-50 dark:hover:bg-white/5 transition-colors"
            >
              <Plus size={13} /> {sceneName(use)}
            </button>
          ))}
        </div>
      )}
      {error && <p role="alert" className="text-[12px] text-red-600 dark:text-red-400">{error}</p>}
    </div>
  );
}
