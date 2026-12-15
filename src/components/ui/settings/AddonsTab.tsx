import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { open } from "@tauri-apps/plugin-dialog";
import { useCallback, useEffect, useState } from "react";
import { type Addon, type AddonProblem, loadAddons, problems as lastProblems, reloadAddons, userDir } from "../../../hooks/useAddons";
import { call } from "../../../services/backend";
import { callSidecar } from "../../../services/sidecar";
import { Dialog, dialogButton } from "../Dialog";
import { AlertTriangle, FolderOpen, Plus, Store, Trash2 } from "../icons";
import { Row, secondaryButton, Section } from "../SettingsParts";
import { Switch } from "../Switch";
import { Tip } from "../Tip";
import { AddonCatalog } from "./AddonCatalog";

const kindName = (kind: string) =>
  ({
    theme: t`Themes`,
    "card-style": t`Card styles`,
    storyboard: t`Storyboards`,
    component: t`Banner components`,
    scene: t`Scenes`,
    voice: t`Voices`,
    "clip-effect": t`Clip effects`,
    "script-writer": t`Script writers`,
    importer: t`Importers`,
    "narration-style": t`Narration styles`,
  })[kind] ?? kind;

// Where an add-on's own settings are edited: only voice add-ons have a form so far (Settings > Voice).
export function AddonsTab() {
  const [addons, setAddons] = useState<Addon[]>([]);
  const [problems, setProblems] = useState<AddonProblem[]>([]);
  // the mode says where a failure shows: a catalog install reports inside the open marketplace, everything else at the top
  const [error, setError] = useState({ mode: "", text: "" });
  // one install at a time: there is a single confirm dialog
  const [busy, setBusy] = useState(false);
  const [market, setMarket] = useState(false);
  const [removing, setRemoving] = useState<Addon>();
  const [needsConfirm, setNeedsConfirm] = useState<(go: boolean) => void>();

  const refresh = useCallback(async () => {
    reloadAddons();
    setAddons(await loadAddons());
    setProblems(lastProblems);
  }, []);
  useEffect(() => void refresh(), [refresh]);

  const run = async (mode: string, payload: object) => {
    const reply = await callSidecar<Record<string, never>>(mode, payload);
    await refresh();
    setError({ mode, text: reply.success ? "" : reply.error });
    return reply;
  };

  // Resolves once the install is over, the confirmation included, so the caller can stay busy until then.
  const install = async (mode: string, payload: object) => {
    const reply = await run(mode, { ...payload, confirmCode: false });
    // install.py refuses a code add-on with "... needs the user's confirmation"; ask, then send it again.
    if (reply.success || !reply.error.includes("needs the user's confirmation")) return;
    setError({ mode, text: "" });
    await new Promise<unknown>((done) => {
      setNeedsConfirm(() => (go: boolean) => done(go && run(mode, { ...payload, confirmCode: true })));
    });
  };

  const exclusive = async (job: () => Promise<void>) => {
    setBusy(true);
    try {
      await job();
    } finally {
      setBusy(false);
    }
  };

  const pick = () =>
    exclusive(async () => {
      const path = await open({ multiple: false, filters: [{ name: t`Navivi add-on`, extensions: ["nvv.addon"] }] });
      if (typeof path === "string") await install("addon_install", { path });
    });

  const answer = (go: boolean) => {
    setNeedsConfirm(undefined);
    needsConfirm?.(go);
  };

  const kinds = [...new Set(addons.map((a) => a.kind))];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[12px] text-zinc-500 dark:text-zinc-400">
          <Trans>Add-ons add voices, looks and tools. Install only ones you trust.</Trans>
        </p>
        <div className="flex items-center gap-2 shrink-0">
          <button type="button" onClick={() => setMarket(true)} className={secondaryButton}>
            <Store className="w-3.5 h-3.5" />
            <Trans>Marketplace</Trans>
          </button>
          <button type="button" onClick={() => void call("open_in_explorer", { path: userDir }).catch(() => undefined)} className={secondaryButton}>
            <FolderOpen className="w-3.5 h-3.5" />
            <Trans>Browse installed</Trans>
          </button>
          <button type="button" disabled={busy} onClick={() => void pick()} className={secondaryButton}>
            <Plus className="w-3.5 h-3.5" />
            <Trans>Install from file…</Trans>
          </button>
        </div>
      </div>

      {error.text && !(market && error.mode === "addon_install_catalog") && <p className="text-[12px] text-red-500 break-words">{error.text}</p>}

      {!addons.length && !problems.length && (
        <p className="text-[13px] text-zinc-400"><Trans>No add-ons installed.</Trans></p>
      )}

      {kinds.map((kind) => (
        <Section key={kind} title={kindName(kind)}>
          {addons
            .filter((a) => a.kind === kind)
            .map((a) => (
              <Row
                key={a.id}
                title={`${a.name} ${a.version}`}
                description={a.runsCode ? t`Runs code on this PC` : undefined}
                badge={
                  a.builtin ? (
                    <span className="px-1.5 py-px rounded-md bg-navi/10 text-navi text-[11px] font-medium">
                      <Trans>Built-in</Trans>
                    </span>
                  ) : undefined
                }
              >
                <div className="flex items-center gap-3">
                  {a.runsCode && !a.builtin && (
                    <Switch checked={a.enabled} label={t`Enable ${a.name}`} onChange={(enabled) => void run("addon_enable", { id: a.id, enabled })} />
                  )}
                  {!a.builtin && (
                    <button
                      type="button"
                      aria-label={t`Remove`}
                      onClick={() => setRemoving(a)}
                      className="group/tool relative inline-flex items-center justify-center w-8 h-8 rounded-lg text-zinc-500 hover:text-red-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors"
                    >
                      <Trash2 className="w-4 h-4" />
                      <Tip label={t`Remove`} align="end" />
                    </button>
                  )}
                </div>
              </Row>
            ))}
        </Section>
      ))}

      {problems.length > 0 && (
        <Section title={t`Could not be loaded`}>
          {problems.map((p) => (
            <div key={p.folder} className="flex items-start gap-2 px-4 py-3">
              <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-amber-500" />
              <div className="min-w-0">
                <div className="text-[13px] text-zinc-900 dark:text-zinc-100 break-all">{p.folder}</div>
                <div className="text-[12px] text-zinc-500 dark:text-zinc-400 break-words">{p.error}</div>
              </div>
            </div>
          ))}
        </Section>
      )}

      {market && (
        <Dialog
          title={t`Marketplace`}
          width="w-[34rem]"
          onClose={() => setMarket(false)}
          footer={
            <button type="button" className={dialogButton.secondary} onClick={() => setMarket(false)}>
              <Trans>Close</Trans>
            </button>
          }
        >
          <AddonCatalog
            installed={addons}
            busy={busy}
            error={error.mode === "addon_install_catalog" ? error.text : ""}
            onInstall={(id) => void exclusive(() => install("addon_install_catalog", { id }))}
          />
        </Dialog>
      )}

      {removing && (
        <Dialog
          title={t`Remove ${removing.name}?`}
          onClose={() => setRemoving(undefined)}
          footer={
            <>
              <button type="button" className={dialogButton.secondary} onClick={() => setRemoving(undefined)}>
                <Trans>Cancel</Trans>
              </button>
              <button
                type="button"
                className={dialogButton.danger}
                onClick={() => {
                  const id = removing.id;
                  setRemoving(undefined);
                  void run("addon_remove", { id });
                }}
              >
                <Trans>Remove</Trans>
              </button>
            </>
          }
        >
          <p className="text-[13px] text-zinc-600 dark:text-zinc-300">
            <Trans>Its files are deleted from this PC.</Trans>
          </p>
        </Dialog>
      )}

      {needsConfirm && (
        <Dialog
          title={t`This add-on runs code`}
          onClose={() => answer(false)}
          footer={
            <>
              <button type="button" className={dialogButton.secondary} onClick={() => answer(false)}>
                <Trans>Cancel</Trans>
              </button>
              <button
                type="button"
                className={dialogButton.primary}
                onClick={() => answer(true)}
              >
                <Trans>Install</Trans>
              </button>
            </>
          }
        >
          <p className="text-[13px] text-zinc-600 dark:text-zinc-300">
            <Trans>
              This add-on contains a program that runs on this PC with your permissions, once you switch it on. Install it only if you trust where it came from.
            </Trans>
          </p>
        </Dialog>
      )}
    </div>
  );
}
