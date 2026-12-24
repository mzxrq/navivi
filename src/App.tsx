import { Sidebar } from "./features/map/components/Sidebar";
import { MapArea } from "./features/map/components/MapArea";
import { EditorView } from "./features/editor/EditorView";
import { TitleBar } from "./components/ui/TitleBar";
import { TopBar } from "./components/ui/TopBar";
import { ProjectManager } from "./components/view/ProjectManager";
import { NewProject } from "./components/ui/NewProject";
import { AppSettings } from "./components/ui/AppSettings";
import { SetupGate } from "./components/ui/setup/SetupGate";
import { VcRuntimeGate } from "./components/ui/setup/VcRuntimeGate";
import { Toast } from "./components/ui/Toast";
import { InstallToast } from "./components/ui/setup/InstallToast";
import { lazy, Suspense, useEffect } from "react";
import { pruneImports } from "./services/pruneImports";
import { useUI } from "./hooks/useUI";
import { useAssistant } from "./hooks/useAssistant";
import "./App.css";
import { StatusBar } from "./components/ui/StatusBar";
import { ContextMenu } from "./components/ui/ContextMenu";
import { useAutoSave } from "./hooks/useAutoSave";
import { useAutoFurigana } from "./hooks/useAutoFurigana";
import { useBackgroundWork } from "./hooks/useBackgroundWork";
import { ExportProjectDialog } from "./components/ui/ExportProjectDialog";
import { ExportCsvDialog } from "./components/ui/ExportCsvDialog";

// Loaded when first opened, so Vite keeps them out of the main bundle.
const AssistantPanel = lazy(() => import("./features/assistant/AssistantPanel").then((m) => ({ default: m.AssistantPanel })));
const AutoDirectorModal = lazy(() => import("./components/ui/AutoDirectorModal").then((m) => ({ default: m.AutoDirectorModal })));

export default function App() {
  const { currentView, editorMode, autoDirectorData } = useUI();
  const { panelOpen } = useAssistant();
  useAutoSave();
  useEffect(() => void pruneImports(), []);
  useAutoFurigana();
  useBackgroundWork();

  return (
    <div
      className="flex flex-col h-screen w-screen bg-frame overflow-hidden text-zinc-900 dark:text-zinc-100 selection:bg-emerald-500/30 relative transition-colors"
      onKeyDown={(e) => {
        if (e.key === "F12") e.preventDefault();
      }}
      tabIndex={0}
    >
      <TitleBar />
      <AppSettings />
      <SetupGate />
      <VcRuntimeGate />

      {(currentView === "title_screen" || currentView === "new_project") && (
        <ProjectManager />
      )}

      {currentView === "new_project" && <NewProject />}

      {currentView === "editor" && (
        <div className="shrink-0 pt-9 pb-3 short:py-1">
          <TopBar />
        </div>
      )}
      {currentView === "editor" && (
        <div className="flex flex-1 min-h-0 overflow-hidden relative animate-in fade-in zoom-in-95 duration-300">
          {editorMode === "map" ? (
            <>
              <Sidebar />
              <div className="flex flex-col flex-1 h-full relative">
                <MapArea />
              </div>
            </>
          ) : (
            <EditorView />
          )}
        </div>
      )}

      <Suspense fallback={null}>
        {panelOpen && <AssistantPanel />}
        {autoDirectorData && <AutoDirectorModal />}
      </Suspense>
      <ContextMenu />
      <Toast />
      <InstallToast />
      {currentView === "editor" && <StatusBar />}
      <ExportProjectDialog />
      <ExportCsvDialog />
    </div>
  );
}
