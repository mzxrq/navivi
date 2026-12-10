import { useLingui } from "@lingui/react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useEffect, useState } from "react";
import type { Addon } from "../../../hooks/useAddons";
import { callSidecar } from "../../../services/sidecar";
import { Row, secondaryButton } from "../SettingsParts";

type Entry = {
  id: string;
  name: string;
  description: string;
  version: string;
  runsCode: boolean;
  state: "install" | "installed" | "update";
};

const reveal = (el: HTMLElement | null) => el?.scrollIntoView?.({ block: "nearest" });

type Props = { installed: Addon[]; busy: boolean; error: string; onInstall: (id: string) => void };

export function AddonCatalog({ installed, busy, error, onInstall }: Props) {
  const { i18n } = useLingui();
  // entries: null when the list could not be fetched; `of` is the installed list they were asked for
  const [list, setList] = useState<{ of: Addon[]; entries: Entry[] | null }>();

  useEffect(() => {
    let live = true;
    // not the shared call: it could hand back a fetch that began before an install
    void callSidecar<{ addons: Entry[] }>("addon_catalog", { lang: i18n.locale }).then((reply) => {
      if (live) setList({ of: installed, entries: reply.success ? reply.addons : null });
    });
    return () => void (live = false);
  }, [installed, i18n.locale]);

  if (!list) return <p className="text-[13px] text-zinc-400"><Trans>Loading…</Trans></p>;
  const { entries } = list;
  // until the list is re-read, an "Install" button may be for what was just installed
  const stale = list.of !== installed;

  return (
    <div className="rounded-xl border border-zinc-200 dark:border-white/10 divide-y divide-zinc-100 dark:divide-white/5">
      {error && (
        <p key={error} ref={reveal} className="px-4 py-3 text-[12px] text-red-500 break-words">
          {error}
        </p>
      )}
      {!entries?.length && (
        <p className="px-4 py-3 text-[13px] text-zinc-400">
          {entries ? <Trans>Nothing to add yet.</Trans> : <Trans>The add-on list could not be loaded.</Trans>}
        </p>
      )}
      {entries?.map((e) => (
        <Row
          key={e.id}
          title={`${e.name} ${e.version}`}
          description={[e.description, e.runsCode && e.state === "update" && t`Switch it on again after updating.`].filter(Boolean).join(" ")}
        >
          {e.state === "installed" ? (
            <span className="text-[12px] text-zinc-400">
              <Trans>Installed</Trans>
            </span>
          ) : (
            <button type="button" disabled={busy || stale} onClick={() => onInstall(e.id)} className={secondaryButton}>
              {e.state === "update" ? <Trans>Update</Trans> : <Trans>Install</Trans>}
            </button>
          )}
        </Row>
      ))}
    </div>
  );
}
