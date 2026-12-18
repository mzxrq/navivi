import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useLingui } from "@lingui/react";
import type { ProjectStats } from "../../../hooks/useProjectStats";
import type { RecentProjects } from "../../../types";
import { formatSize } from "../../../utils/formatSize";
import { Map } from "../../ui/icons";
import { PanelHeader } from "./PanelHeader";
import { ProjectThumb } from "./ProjectThumb";
import { formatOpened } from "./projectFormat";
import { accentPill, mutedText, panel, raisedPill } from "./styles";

type Props = {
  project: RecentProjects | undefined;
  stats: ProjectStats | undefined;
  onOpen: () => void;
  onNew: () => void;
  onQuickRender: () => void;
  onVersion?: () => void;
  onShare: () => void;
  onReveal: () => void;
};

export function SelectedPanel({ project, stats, onOpen, onNew, onQuickRender, onVersion, onShare, onReveal }: Props) {
  const { i18n } = useLingui();
  const opened = project ? formatOpened(project.lastOpened, i18n.locale) : null;
  const rows = [
    stats?.stops === undefined ? null : { label: t`Stops`, value: String(stats.stops) },
    stats?.bytes === undefined ? null : { label: t`Folder`, value: formatSize(stats.bytes) },
    opened?.relative ? { label: t`Last opened`, value: opened.relative, title: opened.full } : null,
  ].filter((r): r is { label: string; value: string; title?: string } => r !== null);
  const actions = [
    { label: t`Create video`, onClick: onQuickRender },
    onVersion && { label: t`Language version`, onClick: onVersion },
    { label: t`Export for sharing`, onClick: onShare },
    { label: t`Show folder`, onClick: onReveal },
  ].filter((a): a is { label: string; onClick: () => void } => !!a);

  return (
    <section aria-label={t`Selected`} className={`${panel} overflow-y-auto custom-scrollbar`}>
      <PanelHeader>
        <Trans>Selected</Trans>
      </PanelHeader>
      {!project ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-2xl bg-tile px-4 py-8 text-center">
          <Map className="size-7 text-zinc-400" />
          <p className={`text-[13px] ${mutedText}`}>
            <Trans>Start a new project and it shows up here.</Trans>
          </p>
          <button type="button" onClick={onNew} className={`${accentPill} h-10 px-5 text-[13px]`}>
            <Trans>New project</Trans>
          </button>
        </div>
      ) : (
        <>
          <div className="flex shrink-0 flex-col gap-3 short:flex-row short:items-center">
            <ProjectThumb project={project} className="shrink-0 rounded-xl short:w-24" />
            <h2 className="min-w-0 break-words text-xl font-bold leading-7 short:text-lg short:leading-6 text-zinc-900 dark:text-zinc-100">{project.name}</h2>
          </div>
          {rows.length > 0 && (
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm leading-5">
              {rows.map((r) => (
                <div key={r.label} className="contents">
                  <dt className={mutedText}>{r.label}</dt>
                  <dd className="min-w-0 truncate text-zinc-900 dark:text-zinc-100" title={r.title}>
                    {r.value}
                  </dd>
                </div>
              ))}
            </dl>
          )}
          <div className="mt-auto flex flex-col gap-3 pt-1">
            <button type="button" onClick={onOpen} className={`${accentPill} h-12 text-[15px]`}>
              <Trans>Open</Trans>
            </button>
            <div className="grid grid-cols-1 gap-2 min-[1300px]:grid-cols-2">
              {actions.map((a, i) => (
                <button key={a.label} type="button" onClick={a.onClick} className={`${raisedPill} min-h-10 short:min-h-9 whitespace-nowrap px-1 text-[13px] ${i === actions.length - 1 && actions.length % 2 === 1 ? "min-[1300px]:col-span-2" : ""}`}>
                  {a.label}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
