import { t } from "@lingui/core/macro";
import { useLingui } from "@lingui/react";
import { Trans } from "@lingui/react/macro";
import { Fragment, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useAnimatedUnmount } from "../../hooks/useAnimatedUnmount";
import { useUI } from "../../hooks/useUI";
import { useWorkspace } from "../../hooks/useWorkspace";
import { db } from "../../services/db";
import { GLOBAL_DICTIONARY_KEY } from "../../config/constants";
import { Download, Film, Gauge, Images, Info, Key, LayoutGrid, MapIcon, Mic, NaviviType, Palette, Puzzle, Route, Settings, Sparkles, Subtitles, X } from "./icons";
import { ComponentsChecklist } from "./setup/ComponentsChecklist";
import { AboutPanel } from "./AboutPanel";
import { OpenProjectSettings, type ProjectGroup } from "../view/ProjectSettingsModal";
import { AiModelsTab } from "./settings/AiModelsTab";
import { ApiKeysTab } from "./settings/ApiKeysTab";
import { AppearanceTab } from "./settings/AppearanceTab";
import { GeneralTab } from "./settings/GeneralTab";
import { type DictionaryEntry, PronunciationTab } from "./settings/PronunciationTab";
import { AddonsTab } from "./settings/AddonsTab";

type SettingsTab =
  | "general"
  | "appearance"
  | "api"
  | `project:${ProjectGroup}`
  | "ai"
  | "setup"
  | "addons"
  | "about"
  | "tts_dictionary";



export function AppSettings() {
  const { settings, setIsDirty } = useWorkspace();
  useLingui(); // re-render on a language change
  const { showAppSettings, setShowAppSettings, currentView } = useUI();

  const [activeTab, setActiveTab] = useState<SettingsTab>("general");

  useEffect(() => {
    const handleOpenTab = (e: CustomEvent) => {
      if (e.detail) {
        setActiveTab(e.detail === "project" ? "project:video" : (e.detail as SettingsTab));
      }
    };
    window.addEventListener("open-app-settings-tab", handleOpenTab);
    return () =>
      window.removeEventListener("open-app-settings-tab", handleOpenTab);
  }, []);
  const { shouldRender, isAnimatingOut } = useAnimatedUnmount(
    showAppSettings,
    150,
  );

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape" && showAppSettings) {
        setShowAppSettings(false);
      }
    };
    window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [showAppSettings, setShowAppSettings]);

  // Voice and video settings belong to a project; outside the editor only app-wide tabs are shown.
  const inEditor = currentView === "editor";
  useEffect(() => {
    if (activeTab === "ai" && !settings.ai_features_enabled)
      setActiveTab("general");
    if (!inEditor && activeTab.startsWith("project:"))
      setActiveTab("general");
  }, [activeTab, settings.ai_features_enabled, inEditor]);

  const [dictScope, setDictScope] = useState<"project" | "global">("project");
  const [globalDictionary, setGlobalDictionary] = useState<DictionaryEntry[]>(
    [],
  );
  const globalSaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!showAppSettings) return;
    db.appSettings
      .get<DictionaryEntry[]>(GLOBAL_DICTIONARY_KEY)
      .then((saved) => setGlobalDictionary(Array.isArray(saved) ? saved : []))
      .catch((err) =>
        console.error(
          "Could not load the shared pronunciation dictionary:",
          err,
        ),
      );
  }, [showAppSettings]);

  const saveGlobalDictionary = (next: DictionaryEntry[]) => {
    setGlobalDictionary(next);
    if (globalSaveTimer.current) clearTimeout(globalSaveTimer.current);
    globalSaveTimer.current = setTimeout(
      () =>
        db.appSettings
          .set(GLOBAL_DICTIONARY_KEY, next)
          .catch((err) =>
            console.error("Could not save the shared dictionary:", err),
          ),
      400,
    );
    if (inEditor) setIsDirty(true); // the open project keeps a copy, written on its next save
  };

  if (!shouldRender) return null;

  type TabInfo = { id: SettingsTab; icon: any; label: string };
  type TabGroup = { heading?: string; tabs: TabInfo[] };
  const projectTabs: TabInfo[] = [
    { id: "project:video", icon: Film, label: t`Video` },
    { id: "project:route", icon: Route, label: t`Route and map` },
    { id: "project:pace", icon: Gauge, label: t`Pace and camera` },
    { id: "project:photos", icon: Images, label: t`Photos and cards` },
    { id: "project:overview", icon: MapIcon, label: t`Overview and outro` },
    { id: "project:voice", icon: Subtitles, label: t`Voice and subtitles` },
    { id: "project:layout", icon: LayoutGrid, label: t`Page layout` },
  ];
  const pronunciation: TabInfo = { id: "tts_dictionary", icon: Mic, label: t`Pronunciation` };
  const appTabs: TabInfo[] = [
    { id: "general", icon: Settings, label: t`General` },
    { id: "appearance", icon: Palette, label: t`Appearance` },
    { id: "api", icon: Key, label: t`API keys` },
    ...(settings.ai_features_enabled ? [{ id: "ai" as const, icon: Sparkles, label: t`AI models` }] : []),
    { id: "setup", icon: Download, label: t`Setup` },
    { id: "addons", icon: Puzzle, label: t`Add-ons` },
    { id: "about", icon: Info, label: t`About` },
  ];
  const tabGroups: TabGroup[] = inEditor
    ? [{ heading: t`This video`, tabs: projectTabs }, { heading: "Navivi", tabs: [pronunciation, ...appTabs] }]
    : [{ tabs: [pronunciation] }, { tabs: appTabs }];
  const tabs = tabGroups.flatMap((group) => group.tabs);
  const activeLabel = tabs.find((tab) => tab.id === activeTab)?.label;

  return createPortal(
    <div
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) setShowAppSettings(false);
      }}
      className={`fixed inset-x-0 top-9 bottom-0 short:top-0 short:pt-14 z-99999 flex items-center justify-center p-4 bg-zinc-950/30 backdrop-blur-[2px] select-none ${isAnimatingOut ? "animate-out fade-out duration-150" : "animate-in fade-in duration-150"}`}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t`Settings`}
        className={`flex w-[clamp(46rem,78vw,72rem)] max-w-full h-[clamp(34rem,82vh,52rem)] max-h-full rounded-2xl overflow-hidden bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-white/10 shadow-2xl ${isAnimatingOut ? "animate-out zoom-out-95 duration-150" : "animate-in zoom-in-95 duration-150"}`}
      >
        <nav className="w-52 min-[1100px]:w-56 max-[700px]:w-40 shrink-0 flex flex-col p-2 bg-zinc-50 dark:bg-black/20 border-r border-zinc-200/80 dark:border-white/5">
          <h2 className="px-2.5 pt-2 pb-3 text-[13px] font-semibold text-zinc-900 dark:text-zinc-100">
            <Trans>Settings</Trans>
          </h2>
          <div
            role="tablist"
            aria-orientation="vertical"
            className="flex flex-col gap-0.5 min-h-0 overflow-y-auto custom-scrollbar"
          >
            {tabGroups.map((group, index) => (
              <Fragment key={group.tabs[0].id}>
                {group.heading ? (
                  <div className={`px-2.5 pb-1 text-[11px] font-medium text-zinc-500 dark:text-zinc-400 ${index > 0 ? "pt-3" : ""}`}>{group.heading}</div>
                ) : (
                  index > 0 && <div role="separator" className="my-1.5 mx-2.5 h-px bg-zinc-200/80 dark:bg-white/10" />
                )}
                {group.tabs.map(({ id, icon: Icon, label }) => {
                  const active = activeTab === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setActiveTab(id)}
                      className={`flex shrink-0 items-center gap-2.5 h-8 px-2.5 rounded-lg text-[13px] text-left whitespace-nowrap transition-colors ${
                        active
                          ? "bg-navi/10 text-navi font-medium"
                          : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-200/60 dark:hover:bg-white/5 hover:text-zinc-900 dark:hover:text-zinc-100"
                      }`}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      {label}
                    </button>
                  );
                })}
              </Fragment>
            ))}
          </div>
          <NaviviType className="mt-auto mb-2 mx-2.5 h-3.5 self-start text-zinc-300 dark:text-zinc-700" />
        </nav>

        <div className="flex-1 min-w-0 flex flex-col">
          <header className="flex items-center justify-between h-12 pl-6 pr-3 shrink-0 border-b border-zinc-100 dark:border-white/5">
            <h3 className="text-[14px] font-semibold text-zinc-900 dark:text-zinc-100">
              {activeLabel}
            </h3>
            <button
              type="button"
              onClick={() => setShowAppSettings(false)}
              aria-label={t`Close`}
              title={t`Close`}
              className="flex items-center justify-center w-8 h-8 rounded-lg text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 dark:hover:text-zinc-200 dark:hover:bg-white/5 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </header>

          <div
            key={activeTab}
            className="flex-1 overflow-y-auto custom-scrollbar px-6 py-5 animate-in fade-in duration-150"
          >
            <div className="space-y-6">
            {activeTab === "general" && <GeneralTab />}

            {activeTab === "appearance" && <AppearanceTab />}

            {activeTab === "api" && <ApiKeysTab />}

            {activeTab.startsWith("project:") && <OpenProjectSettings group={activeTab.slice("project:".length) as ProjectGroup} />}

            {activeTab === "setup" && <ComponentsChecklist />}

            {activeTab === "addons" && <AddonsTab />}

            {activeTab === "about" && <AboutPanel />}

            {activeTab === "tts_dictionary" && (
              <PronunciationTab
                inEditor={inEditor}
                dictScope={dictScope}
                setDictScope={setDictScope}
                globalDictionary={globalDictionary}
                saveGlobalDictionary={saveGlobalDictionary}
              />
            )}

            {activeTab === "ai" && settings.ai_features_enabled && (
              <AiModelsTab />
            )}
            </div>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
