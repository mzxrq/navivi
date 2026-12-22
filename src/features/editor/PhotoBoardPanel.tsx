import { useEffect, useMemo, useState } from "react";
import { t } from "@lingui/core/macro";
import { join } from "@tauri-apps/api/path";
import { ErrorBoundary } from "../../components/ui/ErrorBoundary";
import { RotateCcw } from "../../components/ui/icons";
import { Segmented } from "../../components/ui/Segmented";
import { Select } from "../../components/ui/Select";
import { Switch } from "../../components/ui/Switch";
import { videoLookDefaults } from "../../config/constants";
import { useWorkspace } from "../../hooks/useWorkspace";
import { callSidecar } from "../../services/sidecar";
import { Row, Section, TimeField } from "./Inspector";
import { PhotoBoardPreview } from "./PhotoBoardPreview";
import { type BoardPlace, type BoardSpec, type LayerId, LAYER_IDS, mergeSpecLayers, PRESETS, type Preset, readBoard } from "./photoBoard";
import { usePlayerTime } from "./player";

const layerName = (id: LayerId) => ({ photos: t`Photos`, trails: t`Footprint trails`, stamp: t`Totals stamp`, powered_by: t`Powered by` })[id];
const presetName = (p: Preset) => ({ fade: t`Fade`, slide_up: t`Slide up`, pop: t`Pop`, drop: t`Drop`, draw_on: t`Draw on`, stamp: t`Stamp` })[p];

const tab = (on: boolean) =>
  `h-7 px-2.5 rounded-lg text-[12px] font-medium transition-colors ${on ? "bg-navi/10 text-navi" : "text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5"}`;

/** The scrapbook outro's layers: a live preview, then the chosen layer's animation and timing. `start`/`length` place the clip on the timeline. */
export function PhotoBoardPanel({ start, length, onTitle }: { start: number; length: number; onTitle?: () => void }) {
  const { settings, metadata, isDirty, updateSettings, setIsDirty } = useWorkspace();
  const [id, setId] = useState<LayerId>("photos");
  const [spec, setSpec] = useState<BoardSpec | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const time = usePlayerTime();
  const dir = metadata.directory_path;

  const scrapbook = (settings.outro_style ?? videoLookDefaults.outro_style) === "scrapbook";

  // One sidecar call per project and per save (the pictures come from the saved file); a setting change rebuilds the preview without asking again.
  useEffect(() => {
    if (!dir || !scrapbook || isDirty) return;
    let live = true;
    setFailed(false);
    join(dir, "job_config.json")
      .then((job_config) => callSidecar<{ spec: BoardSpec }>("photo_board_spec", { job_config }))
      .then((reply) => {
        if (!live) return;
        if (reply.success) setSpec(reply.spec);
        else setFailed(true);
      })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [dir, scrapbook, isDirty, attempt]);

  const stored = settings.photo_board?.layers ?? {};
  const board = useMemo(() => readBoard(settings), [settings]);
  const layers = useMemo(() => (spec ? mergeSpecLayers(spec.layers, settings) : null), [spec, settings]);
  const layer = board[id];

  const save = (next: typeof stored) => {
    updateSettings({ photo_board: { ...settings.photo_board, layers: next } });
    setIsDirty(true);
  };
  const write = (patch: Record<string, unknown>) => save({ ...stored, [id]: { ...stored[id], ...patch } });
  const reset = () => {
    const { [id]: _gone, ...rest } = stored;
    save(rest);
  };

  if (!scrapbook) return null;

  const inside = time >= start && time < start + length;
  const presets = PRESETS.map((p) => ({ value: p, label: presetName(p) }));
  const outs = [{ value: "none" as const, label: t`None` }, ...presets];

  const problem = (
    <div role="alert" className="flex items-center justify-between gap-2 text-[12px] text-zinc-500 dark:text-zinc-400">
      {t`something-went-wrong`}
      <button type="button" className={tab(true)} onClick={() => setAttempt((n) => n + 1)}>{t`Try again`}</button>
    </div>
  );

  return (
    <>
      <Section title={t`Photo board`}>
        {failed && !spec ? problem : spec && layers && (
          <ErrorBoundary key={attempt} fallback={problem}>
            <PhotoBoardPreview spec={spec} layers={layers} time={inside ? time - start : 0} />
          </ErrorBoundary>
        )}
      </Section>
      <Section title={t`Layers`}>
        <div className="flex flex-wrap gap-1 -mx-1">
          {onTitle && (
            <button type="button" className={tab(false)} onClick={onTitle}>
              {t`Title`}
            </button>
          )}
          {LAYER_IDS.map((l) => (
            <button key={l} type="button" aria-pressed={l === id} className={tab(l === id)} onClick={() => setId(l)}>
              {layerName(l)}
            </button>
          ))}
        </div>
        <Row label={t`Animation in`}>
          <Select label={t`Animation in`} value={layer.in} options={presets} onChange={(v) => write({ in: v })} />
        </Row>
        <Row label={t`Animation out`}>
          <Select label={t`Animation out`} value={layer.out} options={outs} onChange={(v) => write({ out: v })} />
        </Row>
        {id !== "photos" && (
          <Row label={t`After the previous layer`}>
            <Switch checked={layer.start === null} label={t`After the previous layer`} onChange={(on) => write({ start: on ? null : 0 })} />
          </Row>
        )}
        {layer.start !== null && (
          <Row label={t`Starts`}>
            <TimeField value={layer.start} min={0} max={60} onCommit={(v) => write({ start: v })} />
          </Row>
        )}
        <Row label={t`Duration`}>
          <TimeField value={layer.duration} min={0.1} max={10} onCommit={(v) => write({ duration: v })} />
        </Row>
        {layer.gap !== null && (
          <Row label={t`One after another`}>
            <TimeField value={layer.gap} min={0} max={10} onCommit={(v) => write({ gap: v })} />
          </Row>
        )}
        {layer.place !== null && (
          <Row label={t`Place`}>
            <Segmented<BoardPlace>
              compact
              label={t`Place`}
              value={layer.place}
              onChange={(v) => write({ place: v })}
              options={[{ id: "footer", label: t`Footer` }, { id: "center", label: t`Center` }]}
            />
          </Row>
        )}
        <Row label={t`Hide`}>
          <Switch checked={layer.hidden} label={t`Hide`} onChange={(v) => write({ hidden: v })} />
        </Row>
        <button
          type="button"
          disabled={!(id in stored)}
          onClick={reset}
          className="flex items-center gap-1.5 h-8 px-2.5 -mx-2.5 rounded-lg text-[12px] font-medium text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-40 transition-colors"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          {t`Reset`}
        </button>
      </Section>
    </>
  );
}
