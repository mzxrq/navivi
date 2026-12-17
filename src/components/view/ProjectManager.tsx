import { useState, MouseEvent, lazy, Suspense } from "react";
import { useProjectStats } from "../../hooks/useProjectStats";
import { useAppVersion } from "../../hooks/useAppVersion";
import { readTextFile, readDir } from "@tauri-apps/plugin-fs";
import { join, dirname } from "@tauri-apps/api/path";
import { useUI } from "../../hooks/useUI";
import { useWorkspace } from "../../hooks/useWorkspace";
import { Copy, Edit3, Film, Folder, FolderOpen, Globe, Plus, Settings, Trash2, UploadCloud } from "../ui/icons";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ProjectSettingsModal } from "./ProjectSettingsModal";
import { useAiReady } from "../../hooks/useAiReady";
import { useEnglishVoiceReady } from "../../hooks/useEnglishVoiceReady";
import { duplicateProject, listRecents, removeRecent, renameRecent } from "../../services/projectStore";
import { runStage } from "../../services/sidecar";
import { MenuEntry, openContextMenu, separator } from "../ui/menuItems";
import { Dialog, dialogButton, dialogInput } from "../ui/Dialog";
const LanguageVersionDialog = lazy(() => import("./LanguageVersionDialog").then((m) => ({ default: m.LanguageVersionDialog })));
import { call } from "../../services/backend";
import { emitAppEvent } from "../../utils/appEvents";
import { setNewProjectStart } from "../../utils/pendingImport";
import type { RecentProjects } from "../../types";
import { NewVideoPanel } from "./projects/NewVideoPanel";
import { PanelHeader } from "./projects/PanelHeader";
import { ProjectsPanel, type ViewMode } from "./projects/ProjectsPanel";
import { ProjectsRail } from "./projects/ProjectsRail";
import { SelectedPanel } from "./projects/SelectedPanel";
import { TemplateTile } from "./projects/TemplateTile";
import { accentPill, focusRing, panel, panelPill } from "./projects/styles";

type ModalActionType = "rename" | "duplicate" | "remove" | "settings" | "version" | null;

const VIEW_MODE_KEY = "navivi_project_view";

export function ProjectManager() {
  const aiReady = useAiReady();
  const englishVoiceReady = useEnglishVoiceReady();
  const { setCurrentView, showToast, setShowAppSettings } = useUI();
  const version = useAppVersion();
  const {
    loadProject,
    recentProjects,
    setRecentProjects,
    resetWorkspace,
    isProjectLoading,
  } = useWorkspace();

  const [viewMode, setViewModeState] = useState<ViewMode>(() => {
    try {
      return localStorage.getItem(VIEW_MODE_KEY) === "list" ? "list" : "grid";
    } catch {
      return "grid";
    }
  });
  const setViewMode = (mode: ViewMode) => {
    setViewModeState(mode);
    try {
      localStorage.setItem(VIEW_MODE_KEY, mode);
    } catch {}
  };
  const [tab, setTab] = useState<"projects" | "templates">("projects");
  const [selectedPath, setSelectedPath] = useState<string>();

  // Modal States
  const [modalState, setModalState] = useState<{
    type: ModalActionType;
    project: any;
  }>({ type: null, project: null });
  const [modalInput, setModalInput] = useState("");

  const handleQuickRender = async (project: any) => {
    try {
      let configPath = project.path;
      try {
        await readDir(project.path);
        // It's a folder!
        configPath = await join(project.path, "job_config.json");
      } catch {
        // It's a file
        if (project.path.endsWith(".nvv")) {
          try {
            const fileContent = await readTextFile(project.path);
            JSON.parse(fileContent);
          } catch {
            // It might be a legacy .nvv inside a folder
            const dir = await dirname(project.path);
            const candidate = await join(dir, "job_config.json");
            try {
              const fileContent = await readTextFile(candidate);
              JSON.parse(fileContent);
              configPath = candidate;
            } catch {
              showToast(
                t`This project is archived. Please open it first to render`,
                "info",
              );
              return;
            }
          }
        }
      }

      showToast(t`Quick Render started for ` + project.name, "info");
      await runStage(configPath, "concat");
      showToast(t`Quick Render complete for ` + project.name, "success");
    } catch (err: any) {
      showToast(
        t`Could not render project directly: ` + (err?.message || err),
        "error",
      );
    }
  };

  const handleOpenProject = async (path?: string, isFolder = false) => {
    try {
      const success = await loadProject(path, isFolder);
      if (success) {
        setCurrentView("editor");
        showToast(t`Project loaded successfully`, "success");
      }
    } catch (err: any) {
      showToast(t`Failed to load project: ` + (err?.message || err), "error");
    }
  };

  const handleOpenDemo = async () => {
    try {
      const demoPath = "/defaults/demo/kyoto_demo.nvv";
      const res = await fetch(demoPath);
      const demoText = await res.text();

      const { appLocalDataDir, join } = await import("@tauri-apps/api/path");
      const { writeTextFile, mkdir } = await import("@tauri-apps/plugin-fs");

      const localDataDir = await appLocalDataDir();
      const demoFolder = await join(localDataDir, "demo");
      try {
        await mkdir(demoFolder, { recursive: true });
      } catch (e) {}

      const absoluteDemoPath = await join(demoFolder, "kyoto_demo.nvv");
      await writeTextFile(absoluteDemoPath, demoText);

      await handleOpenProject(absoluteDemoPath);
    } catch (e) {
      console.error("Failed to load demo route:", e);
      showToast(t`Failed to load demo route`, "error");
    }
  };

  const handleNewProject = () => {
    resetWorkspace();
    setCurrentView("new_project");
  };

  const openModal = (type: ModalActionType, project: any) => {
    setModalState({ type, project });
    setModalInput(
      type === "duplicate" ? `${project.name} (Copy)` : project.name,
    );
  };

  const closeModal = () => {
    setModalState({ type: null, project: null });
    setModalInput("");
  };

  const executeModalAction = async () => {
    const { type, project } = modalState;
    if (!project) return;

    try {
      if (type === "remove") {
        await removeRecent(project);
        if (setRecentProjects) {
          setRecentProjects((prev: any[]) =>
            prev.filter((p) => p.path !== project.path),
          );
        }
        showToast(t`Project removed from recent list`, "success");
      } else if (type === "rename") {
        if (!modalInput.trim() || modalInput === project.name)
          return closeModal();
        await renameRecent(project, modalInput.trim());
        if (setRecentProjects) {
          setRecentProjects((prev: any[]) =>
            prev.map((p) =>
              p.path === project.path ? { ...p, name: modalInput } : p,
            ),
          );
        }
        showToast(t`Project renamed successfully`, "success");
      } else if (type === "duplicate") {
        if (!modalInput.trim()) return closeModal();
        await duplicateProject(project, modalInput.trim());
        if (setRecentProjects) setRecentProjects(await listRecents());
        showToast(t`Project duplicated`, "success");
      }
    } catch (err) {
      if (type === "rename") {
        showToast(t`Failed to rename project`, "error");
      } else if (type === "duplicate") {
        showToast(t`Failed to duplicate project`, "error");
      } else if (type === "remove") {
        showToast(t`Failed to remove project`, "error");
      } else {
        showToast(t`Failed to update project`, "error");
      }
    }

    closeModal();
  };

  const isArchive = (project: RecentProjects) => project.path.toLowerCase().endsWith(".nvv");

  const startVersion = (project: RecentProjects) => {
    if (isArchive(project)) {
      showToast(t`This project is still an archive file. Open it once, then make a version of it.`, "info");
      return;
    }
    openModal("version", project);
  };

  // An entry that still points at an old .nvv archive is already one file to share.
  const shareProject = (project: RecentProjects) => {
    if (isArchive(project)) {
      showToast(t`This project is still an archive file. Open it once, then export.`, "info");
      return;
    }
    emitAppEvent("export-project", { dir: project.path, name: project.name });
  };

  const revealProject = async (project: RecentProjects) => {
    try {
      await call("open_in_explorer", { path: project.path });
    } catch {
      showToast(t`Could not open file location`, "error");
    }
  };

  const canMakeVersion = !!aiReady && englishVoiceReady;

  const projectMenu = (project: RecentProjects): MenuEntry[] => [
    {
      label: t`Open Project`,
      icon: FolderOpen,
      onSelect: () => handleOpenProject(project.path),
    },
    separator,
    {
      label: t`Rename`,
      icon: Edit3,
      onSelect: () => openModal("rename", project),
    },
    {
      label: t`Duplicate`,
      icon: Copy,
      onSelect: () => {
        if (isArchive(project)) {
          showToast(t`This project is still an archive file. Open it once, then duplicate it.`, "info");
          return;
        }
        openModal("duplicate", project);
      },
    },
    ...(canMakeVersion
      ? [
          {
            label: t`Make a language version...`,
            icon: Globe,
            onSelect: () => startVersion(project),
          },
        ]
      : []),
    {
      label: t`Project settings`,
      icon: Settings,
      onSelect: () => openModal("settings", project),
    },
    {
      label: t`Export for sharing...`,
      icon: UploadCloud,
      onSelect: () => shareProject(project),
    },
    separator,
    {
      label: t`Quick Render`,
      icon: Film,
      onSelect: () => handleQuickRender(project),
    },
    {
      label: t`Reveal in File Explorer`,
      icon: Folder,
      onSelect: () => revealProject(project),
    },
    separator,
    {
      label: t`Remove from List`,
      icon: Trash2,
      danger: true,
      onSelect: () => openModal("remove", project),
    },
  ];

  const openMenuFromButton = (e: MouseEvent<HTMLButtonElement>, project: RecentProjects) => {
    const rect = e.currentTarget.getBoundingClientRect();
    openContextMenu({ clientX: rect.right - 4, clientY: rect.bottom + 4 }, projectMenu(project));
  };

  const openSettings = (name: string) => {
    setShowAppSettings(true);
    emitAppEvent("open-app-settings-tab", name);
  };

  const projects = recentProjects || [];
  const stats = useProjectStats(projects.map((p) => p.path));
  const selected = projects.find((p) => p.path === selectedPath) ?? projects[0];

  return (
    <>
      {isProjectLoading && (
        <div className="fixed inset-x-0 top-10 bottom-0 z-9999 bg-white/60 dark:bg-zinc-950/60 backdrop-blur-sm flex flex-col items-center justify-center gap-3 animate-in fade-in duration-200">
          <div className="w-8 h-8 border-[3px] border-navi/25 border-t-navi rounded-full animate-spin" />
          <p className="text-[13px] font-medium text-zinc-600 dark:text-zinc-300">
            <Trans>Reading Project File...</Trans>
          </p>
        </div>
      )}

      <div className="flex-1 min-h-0 flex flex-col w-full h-full pt-10 bg-frame relative z-10 select-none text-zinc-900 dark:text-zinc-100">
        <div className="grid min-h-0 flex-1 grid-cols-[64px_272px_minmax(0,1fr)_272px] grid-rows-[48px_minmax(0,1fr)_40px] gap-3 p-4 min-[1300px]:grid-cols-[64px_312px_minmax(0,1fr)_304px]">
          <ProjectsRail onAbout={() => openSettings("about")} onSettings={() => openSettings("general")} />

          <div className="col-span-3 flex items-center gap-2">
            <div role="group" aria-label={t`Projects`} className="flex gap-1 rounded-full bg-panel p-1">
              {(
                [
                  { id: "projects", label: t`Projects` },
                  { id: "templates", label: t`Templates` },
                ] as const
              ).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={tab === item.id}
                  onClick={() => setTab(item.id)}
                  className={`h-10 rounded-full px-5 text-sm transition ${focusRing} ${tab === item.id ? "bg-raised font-semibold text-zinc-900 dark:text-zinc-100" : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"}`}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <div className="flex-1" />
            <button type="button" onClick={() => handleOpenProject(undefined, false)} title={t`Open a single project file (.nvv or .zip archive)`} className={`${panelPill} h-12 whitespace-nowrap px-5 text-sm`}>
              <Trans>Open project...</Trans>
            </button>
            <button type="button" onClick={handleNewProject} className={`${accentPill} h-12 whitespace-nowrap px-6 text-sm`}>
              <Plus className="size-4" /> <Trans>New video</Trans>
            </button>
          </div>

          <NewVideoPanel
            aiReady={aiReady}
            onDraw={handleNewProject}
            onGpsFile={() => {
              setNewProjectStart("route");
              handleNewProject();
            }}
            onBrochure={() => (aiReady ? emitAppEvent("assistant-attach") : openSettings("general"))}
            onDemo={handleOpenDemo}
          />

          {tab === "projects" ? (
            <ProjectsPanel
              projects={projects}
              stats={stats}
              selectedPath={selected?.path}
              viewMode={viewMode}
              onViewMode={setViewMode}
              onSelect={(p) => setSelectedPath(p.path)}
              onOpen={(p) => handleOpenProject(p.path)}
              onContextMenu={(e, p) => openContextMenu(e, projectMenu(p))}
              onMoreMenu={openMenuFromButton}
              onNew={handleNewProject}
            />
          ) : (
            <section aria-label={t`Templates`} className={panel}>
              <PanelHeader>
                <Trans>Templates</Trans>
              </PanelHeader>
              <div className="grid content-start gap-3 min-[1300px]:grid-cols-2">
                <TemplateTile onClick={handleOpenDemo} />
              </div>
            </section>
          )}

          <SelectedPanel
            project={selected}
            stats={selected && stats[selected.path]}
            onOpen={() => selected && handleOpenProject(selected.path)}
            onNew={handleNewProject}
            onQuickRender={() => selected && handleQuickRender(selected)}
            onVersion={canMakeVersion && selected ? () => startVersion(selected) : undefined}
            onShare={() => selected && shareProject(selected)}
            onReveal={() => selected && revealProject(selected)}
          />

          <div className="col-span-4 flex h-10 items-center rounded-full bg-panel px-5 text-[13px] text-zinc-600 dark:text-zinc-400">
            <Trans>Version {version}</Trans>
          </div>
        </div>

        {modalState.type === "settings" && modalState.project && (
          <ProjectSettingsModal
            project={modalState.project}
            onClose={closeModal}
          />
        )}

        {modalState.type === "remove" && modalState.project && (
          <Dialog
            title={<Trans>Remove Project</Trans>}
            onClose={closeModal}
            footer={
              <>
                <button
                  type="button"
                  onClick={closeModal}
                  className={dialogButton.secondary}
                >
                  <Trans>Cancel</Trans>
                </button>
                <button
                  type="button"
                  onClick={executeModalAction}
                  className={dialogButton.danger}
                  autoFocus
                >
                  <Trans>Remove</Trans>
                </button>
              </>
            }
          >
            <p className="text-[13px] leading-relaxed text-zinc-600 dark:text-zinc-300">
              <Trans>
                Are you sure you want to remove{" "}
                <strong className="font-medium text-zinc-900 dark:text-zinc-100">
                  {modalState.project?.name}
                </strong>{" "}
                from your recent list? The original files will remain on your
                computer.
              </Trans>
            </p>
          </Dialog>
        )}

        {modalState.type === "version" && modalState.project && (
          <Suspense fallback={null}>
          <LanguageVersionDialog
            project={modalState.project}
            onClose={closeModal}
            onError={(message) => showToast(t`Could not make the version: ${message}`, "error")}
            onDone={async ({ untranslated }) => {
              if (setRecentProjects) setRecentProjects(await listRecents());
              showToast(
                untranslated > 0
                  ? t`The new version is ready. ${untranslated} texts could not be translated and are still in the old language: check them before generating.`
                  : t`The new version is ready. Read the translation, then generate it.`,
                untranslated > 0 ? "info" : "success",
              );
              closeModal();
            }}
          />
          </Suspense>
        )}

        {(modalState.type === "rename" || modalState.type === "duplicate") &&
          modalState.project && (
            <Dialog
              title={
                modalState.type === "rename" ? (
                  <Trans>Rename Project</Trans>
                ) : (
                  <Trans>Duplicate Project</Trans>
                )
              }
              subtitle={modalState.project.name}
              onClose={closeModal}
              footer={
                <>
                  <button
                    type="button"
                    onClick={closeModal}
                    className={dialogButton.secondary}
                  >
                    <Trans>Cancel</Trans>
                  </button>
                  <button
                    type="button"
                    onClick={executeModalAction}
                    disabled={!modalInput.trim()}
                    className={dialogButton.primary}
                  >
                    <Trans>Confirm</Trans>
                  </button>
                </>
              }
            >
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (modalInput.trim()) executeModalAction();
                }}
              >
                <label className="block mb-1.5 text-[12px] font-medium text-zinc-600 dark:text-zinc-300">
                  {modalState.type === "rename"
                    ? t`New Project Name`
                    : t`Duplicate Project Name`}
                </label>
                <input
                  type="text"
                  value={modalInput}
                  onChange={(e) => setModalInput(e.target.value)}
                  onFocus={(e) => e.currentTarget.select()}
                  className={dialogInput}
                  autoFocus
                />
              </form>
            </Dialog>
          )}
      </div>
    </>
  );
}
