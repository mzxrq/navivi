import { useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useLingui } from "@lingui/react";
import type { ProjectStats } from "../../../hooks/useProjectStats";
import type { RecentProjects } from "../../../types";
import { LayoutGrid, List, Map, MoreVertical, Search } from "../../ui/icons";
import { Tip } from "../../ui/Tip";
import { PanelHeader } from "./PanelHeader";
import { ProjectThumb } from "./ProjectThumb";
import { formatOpened, statsLine } from "./projectFormat";
import { movedIndex } from "./selection";
import { focusRing, mutedText, panel } from "../../ui/frame";

export type ViewMode = "grid" | "list";

type Props = {
  projects: RecentProjects[];
  stats: Record<string, ProjectStats>;
  selectedPath: string | undefined;
  viewMode: ViewMode;
  onViewMode: (mode: ViewMode) => void;
  onSelect: (project: RecentProjects) => void;
  onOpen: (project: RecentProjects) => void;
  onContextMenu: (e: MouseEvent, project: RecentProjects) => void;
  onMoreMenu: (e: MouseEvent<HTMLButtonElement>, project: RecentProjects) => void;
  onNew: () => void;
};

export function ProjectsPanel({ projects, stats, selectedPath, viewMode, onViewMode, onSelect, onOpen, onContextMenu, onMoreMenu, onNew }: Props) {
  const { i18n } = useLingui();
  const [query, setQuery] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const needle = query.trim().toLowerCase();
  const shown = needle ? projects.filter((p) => p.name.toLowerCase().includes(needle)) : projects;
  const tabbable = shown.find((p) => p.path === selectedPath) ?? shown[0];
  const grid = viewMode === "grid";

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const index = shown.findIndex((p) => p.path === selectedPath);
    const cols = grid ? getComputedStyle(e.currentTarget).gridTemplateColumns.split(" ").length : 1;
    const next = movedIndex(e.key, index < 0 ? 0 : index, shown.length, cols);
    if (next === null) return;
    e.preventDefault();
    onSelect(shown[next]);
    listRef.current?.querySelectorAll<HTMLElement>("[role=option]")[next]?.focus();
  };

  const optionProps = (project: RecentProjects) => ({
    role: "option" as const,
    "aria-selected": project.path === selectedPath,
    tabIndex: project === tabbable ? 0 : -1,
    onClick: () => onSelect(project),
    onDoubleClick: () => onOpen(project),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === "Enter" && e.target === e.currentTarget) onOpen(project);
    },
    onContextMenu: (e: MouseEvent) => {
      onSelect(project);
      onContextMenu(e, project);
    },
  });

  const more = (project: RecentProjects) => (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onSelect(project);
        onMoreMenu(e, project);
      }}
      onDoubleClick={(e) => e.stopPropagation()}
      aria-label={t`More actions`}
      className={`group/tool relative flex size-10 shrink-0 items-center justify-center rounded-full bg-panel/90 text-zinc-700 opacity-0 transition hover:brightness-95 focus-visible:opacity-100 group-hover:opacity-100 group-focus-within:opacity-100 dark:text-zinc-200 ${focusRing}`}
    >
      <MoreVertical className="size-4" />
      <Tip label={t`More actions`} align="end" />
    </button>
  );

  return (
    <section aria-label={t`Your projects`} className={panel}>
      <PanelHeader count={projects.length}>
        <Trans>Your projects</Trans>
      </PanelHeader>
      {projects.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 rounded-2xl bg-tile px-6 py-10 text-center">
          <Map className="size-7 text-zinc-400" />
          <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            <Trans>No recent projects</Trans>
          </h3>
          <p className={`max-w-sm text-[13px] ${mutedText}`}>
            <Trans>You don't have any recent workspaces. Create a new project or open an existing .nvv file to get started.</Trans>
          </p>
          <button type="button" onClick={onNew} className={`mt-2 inline-flex h-10 items-center rounded-full bg-navi px-5 text-[13px] font-bold text-on-accent hover:brightness-110 ${focusRing}`}>
            <Trans>New project</Trans>
          </button>
        </div>
      ) : (
        <>
          <div className="flex shrink-0 gap-2">
            <label className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-full bg-tile px-4 focus-within:ring-2 focus-within:ring-zinc-900 dark:focus-within:ring-white">
              <Search className="size-4 shrink-0 text-zinc-500" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t`Search projects`}
                aria-label={t`Search projects`}
                className="min-w-0 flex-1 bg-transparent text-sm text-zinc-900 outline-none placeholder:text-zinc-500 dark:text-zinc-100"
              />
            </label>
            <div role="group" aria-label={t`View`} className="flex shrink-0 gap-1 rounded-full bg-tile p-1">
              {(
                [
                  { id: "grid", icon: LayoutGrid, label: t`Grid View` },
                  { id: "list", icon: List, label: t`List view` },
                ] as const
              ).map(({ id, icon: Icon, label }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => onViewMode(id)}
                  aria-pressed={viewMode === id}
                  aria-label={label}
                  className={`group/tool relative flex size-8 items-center justify-center rounded-full transition ${focusRing} ${viewMode === id ? "bg-raised text-zinc-900 dark:text-zinc-100" : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"}`}
                >
                  <Icon className="size-4" />
                  <Tip label={label} align="end" />
                </button>
              ))}
            </div>
          </div>
          {shown.length === 0 ? (
            <p className={`py-6 text-center text-sm ${mutedText}`}>
              <Trans>No projects match your search.</Trans>
            </p>
          ) : (
            <div
              ref={listRef}
              role="listbox"
              aria-label={t`Your projects`}
              onKeyDown={onKeyDown}
              className={`-m-1 min-h-0 flex-1 overflow-y-auto p-1 custom-scrollbar ${grid ? "grid auto-rows-max grid-cols-2 content-start gap-3 min-[1300px]:grid-cols-3" : "flex flex-col gap-2"}`}
            >
              {shown.map((project) => {
                const opened = formatOpened(project.lastOpened, i18n.locale);
                const meta = [statsLine(stats[project.path], !grid), opened.relative].filter(Boolean).join(" · ");
                const selected = project.path === selectedPath;
                const ring = selected ? "ring-2 ring-navi-800 dark:ring-navi" : "";
                return grid ? (
                  <div key={project.path} {...optionProps(project)} className={`group relative cursor-pointer overflow-hidden rounded-[14px] bg-tile transition hover:brightness-95 dark:hover:brightness-110 ${ring} ${focusRing}`}>
                    <ProjectThumb project={project} />
                    <div className="absolute right-1 top-1">{more(project)}</div>
                    <div className="flex flex-col gap-1 p-3">
                      <div className="truncate text-[15px] font-semibold leading-5 text-zinc-900 dark:text-zinc-100" title={project.name}>
                        {project.name}
                      </div>
                      <div className={`truncate text-[13px] leading-[18px] ${mutedText}`} title={opened.full}>
                        {meta}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div key={project.path} {...optionProps(project)} className={`group flex min-h-14 cursor-pointer items-center gap-3 rounded-xl bg-tile p-2 pr-3 transition hover:brightness-95 dark:hover:brightness-110 ${ring} ${focusRing}`}>
                    <ProjectThumb project={project} className="w-20 shrink-0 rounded-lg" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[15px] font-semibold leading-5 text-zinc-900 dark:text-zinc-100" title={project.path}>
                        {project.name}
                      </div>
                      <div className={`truncate text-[13px] leading-[18px] ${mutedText}`} title={opened.full}>
                        {meta}
                      </div>
                    </div>
                    {more(project)}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}
