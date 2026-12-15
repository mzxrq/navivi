import { useLingui } from "@lingui/react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useEffect, useState } from "react";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { useAddons } from "../../../hooks/useAddons";
import { getLocalModels, modelSeesPhotos, getModelSizes, pullModelStream } from "../../../services/ollamaApi";
import { systemRamGb } from "../../../services/sidecar";
import { DEFAULT_LOCAL_MODEL } from "../../../services/ai/engine";
import { isOnlineProvider, type OnlineProvider } from "../../../services/ai/providers";
import { modelFit } from "../../../utils/modelFit";
import { AlertTriangle, CheckCircle2, ExternalLink, X } from "../icons";
import { OnlineProviderSettings, ProviderPicker } from "./OnlineAiSettings";
import { Row, secondaryButton, Section } from "../SettingsParts";
import { Select } from "../Select";
import { call } from "../../../services/backend";

export function AiModelsTab() {
  const { settings, updateSettings, setIsDirty } = useWorkspace();
  const { i18n } = useLingui();
  const styles = useAddons("narration-style");
  const [localModels, setLocalModels] = useState<string[]>([]);
  const [downloading, setDownloading] = useState<{
    [key: string]: {
      status: string;
      progress: number;
      controller?: AbortController;
      failed?: boolean;
    };
  }>({});

  useEffect(() => {
    getLocalModels().then(setLocalModels);
  }, []);

  // Only a model that is really installed counts as selected; the unset default is not shown as if it were there.
  const configuredModel = settings.ai_model || DEFAULT_LOCAL_MODEL;
  const activeModel = localModels.includes(configuredModel) ? configuredModel : "";
  const [seesPhotos, setSeesPhotos] = useState<boolean | null>(null);
  useEffect(() => {
    let current = true;
    setSeesPhotos(null);
    if (!activeModel) return;
    modelSeesPhotos(activeModel).then(
      (result) => current && setSeesPhotos(result),
    );
    return () => {
      current = false;
    };
  }, [activeModel, localModels]);

  const [modelSizes, setModelSizes] = useState<Record<string, number>>({});
  const [ramGb, setRamGb] = useState<number | undefined>();
  useEffect(() => {
    getModelSizes().then(setModelSizes);
  }, [localModels]);
  useEffect(() => {
    systemRamGb().then(setRamGb);
  }, []);
  const fit = modelFit(modelSizes[activeModel], ramGb);

  const recommendedModels = [
    { id: "gemma4:26b", name: "Gemma 4 (26B)", size: "~16GB" },
    { id: "gemma4:12b", name: "Gemma 4 (12B)", size: "~7.7GB" },
    { id: "gemma4:e4b", name: "Gemma 4 (E4B)", size: "~9.5GB" },
    {
      id: "schroneko/gemma-2-2b-jpn-it",
      name: "Gemma 2 (2B JPN IT)",
      size: "~1.5GB",
    },
    { id: "gemma2:2b", name: "Gemma 2 (2B)", size: "~1.6GB" },
    { id: "qwen2.5:3b", name: "Qwen 2.5 (3B)", size: "~1.9GB" },
  ];

  const handleDownload = async (modelId: string) => {
    const controller = new AbortController();
    setDownloading((prev) => ({
      ...prev,
      [modelId]: { status: i18n._("Starting..."), progress: 0, controller },
    }));

    try {
      await pullModelStream(
        modelId,
        (status, completed, total) => {
          let progress = 0;
          if (completed && total)
            progress = Math.round((completed / total) * 100);

          setDownloading((prev) => {
            if (!prev[modelId]) return prev;
            return {
              ...prev,
              [modelId]: {
                ...prev[modelId],
                status,
                progress: progress || prev[modelId].progress,
              },
            };
          });
        },
        controller.signal,
      );

      // on complete
      setDownloading((prev) => {
        const next = { ...prev };
        delete next[modelId];
        return next;
      });

      // Refresh models
      const updated = await getLocalModels();
      setLocalModels(updated);
    } catch (error: any) {
      console.error("Download failed:", error);
      if (error.name === "AbortError" || error.message?.includes("Abort")) {
        setDownloading((prev) => {
          const next = { ...prev };
          delete next[modelId];
          return next;
        });
      } else {
        setDownloading((prev) => {
          if (!prev[modelId]) return prev;
          // Extract a short error message
          const errMsg = error.message || String(error);
          return {
            ...prev,
            [modelId]: {
              ...prev[modelId],
              status: `Failed: ${errMsg}`,
              progress: 0,
              failed: true,
            },
          };
        });
      }
    }
  };

  const handleCancel = (modelId: string) => {
    const entry = downloading[modelId];
    if (entry?.failed) {
      setDownloading((prev) => {
        const next = { ...prev };
        delete next[modelId];
        return next;
      });
      return;
    }
    entry?.controller?.abort();
  };

  const online = isOnlineProvider(settings.ai_provider);

  return (
    <>
      <ProviderPicker />
      {online ? (
        <OnlineProviderSettings provider={settings.ai_provider as OnlineProvider} />
      ) : (
        <>
      {localModels.length === 0 && (
        <div className="flex items-start gap-2.5 rounded-xl border border-zinc-200 dark:border-white/10 px-4 py-3">
          <div className="flex-1 min-w-0 text-[12px] leading-relaxed text-zinc-500 dark:text-zinc-400">
            <Trans>
              No local models found. To write scripts on this PC, install Ollama and keep it running, then download a model below. Or pick an
              online provider above, which needs nothing installed.
            </Trans>
          </div>
          <button
            type="button"
            className={secondaryButton}
            onClick={() => call("plugin:opener|open_url", { url: "https://ollama.com/download" }).catch(console.error)}
          >
            <ExternalLink className="w-3.5 h-3.5" /> <Trans>Get Ollama</Trans>
          </button>
        </div>
      )}
      <Section title={t`Narration`}>
        <Row
          title={t`Active model`}
          description={t`The model that writes narration scripts and answers in the assistant chat. Only downloaded models are shown.`}
        >
          <Select
            label={t`Active model`}
            value={activeModel}
            placeholder={t`Choose a model`}
            onChange={(model) => {
              updateSettings({ ai_model: model });
              setIsDirty(true);
            }}
            options={
              localModels.length === 0
                ? [{ value: "", label: t`No models installed` }]
                : localModels.map((modelId) => ({ value: modelId, label: modelId }))
            }
            className="w-52"
          />
        </Row>
        {styles.length > 0 && (
          <Row title={t`Narration style`} description={t`How the scripts sound. Add more styles under Add-ons.`}>
            <Select
              label={t`Narration style`}
              value={settings.ai_narration_style ?? ""}
              onChange={(id) => {
                updateSettings({ ai_narration_style: id });
                setIsDirty(true);
              }}
              options={[{ value: "", label: t`Default` }, ...styles.map((a) => ({ value: a.id, label: a.name }))]}
              className="w-52"
            />
          </Row>
        )}
        {fit?.tooBig && (
          <div className="px-4 py-3">
            <div className="flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-[12px] leading-snug text-amber-700 dark:text-amber-400">
              <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
              <span>
                <Trans>
                  This model is about {fit.sizeGb.toFixed(0)} GB and this PC has{" "}
                  {fit.ramGb.toFixed(0)} GB of memory, so it loads slowly and
                  writes only a word or two a second. A 3-4B model is much
                  faster here.
                </Trans>
              </span>
            </div>
          </div>
        )}
        {seesPhotos === false && (
          <div className="px-4 py-3">
            <div className="flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-[12px] leading-snug text-amber-700 dark:text-amber-400">
              <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
              <span>
                <Trans>
                  This model cannot read photos. Scripts for stops with photos
                  are written from the place name and location facts only. A
                  vision model such as Gemma 4 can use the photos.
                </Trans>
              </span>
            </div>
          </div>
        )}
      </Section>

      <Section title={t`Recommended models`}>
        {recommendedModels.map((model) => {
          const isLocal = localModels.some(
            (local) => local === model.id || local.startsWith(model.id + ":"),
          );
          const dlStatus = downloading[model.id];

          return (
            <div key={model.id} className="flex items-center gap-4 px-4 py-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-baseline gap-2">
                  <span className="text-[13px] font-medium text-zinc-900 dark:text-zinc-100">
                    {model.name}
                  </span>
                  <span className="text-[11px] text-zinc-400 tabular-nums">
                    {model.size}
                  </span>
                </div>
                <div className="text-[11px] tracking-tight text-zinc-500 dark:text-zinc-400 truncate select-text">
                  {model.id}
                </div>
              </div>

              <div className="w-40 shrink-0 flex justify-end">
                {dlStatus ? (
                  <div className="flex items-center gap-2 w-full">
                    <div className="flex-1 min-w-0 space-y-1">
                      <span
                        title={dlStatus.status}
                        className={`block text-[11px] truncate ${dlStatus.failed ? "text-red-500" : "text-zinc-500"}`}
                      >
                        {dlStatus.status}
                      </span>
                      <div className="h-1 rounded-full overflow-hidden bg-zinc-200 dark:bg-white/10">
                        <div
                          className={`h-full transition-all duration-300 ease-out ${dlStatus.failed ? "bg-red-500" : "bg-navi"}`}
                          style={{ width: `${dlStatus.progress}%` }}
                        />
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleCancel(model.id)}
                      className="flex items-center justify-center w-7 h-7 rounded-lg text-zinc-400 hover:text-red-500 hover:bg-red-500/10 transition-colors shrink-0"
                      title={dlStatus.failed ? t`Clear` : t`Cancel download`}
                      aria-label={
                        dlStatus.failed ? t`Clear` : t`Cancel download`
                      }
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ) : isLocal ? (
                  <span className="inline-flex items-center gap-1 text-[12px] font-medium text-emerald-600 dark:text-emerald-400">
                    <CheckCircle2 className="w-3.5 h-3.5" />{" "}
                    <Trans>Ready</Trans>
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleDownload(model.id)}
                    className={secondaryButton}
                  >
                    <Trans>Download</Trans>
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </Section>
        </>
      )}
    </>
  );
}
