import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./App.css";
import { ThemeProvider } from "./hooks/useTheme";
import { WorkspaceProvider } from "./hooks/useWorkspace";
import { AssistantProvider } from "./hooks/useAssistant";
import { UIProvider } from "./hooks/useUI";
import { ErrorBoundary } from "./components/ui/ErrorBoundary";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { dynamicActivate } from "./i18n";
import { revealApp } from "./utils/splash";
import { fullScreen } from "./features/editor/fullScreen";

void fullScreen.start();

const savedLocale = localStorage.getItem("navivi_locale") || "en";

dynamicActivate(savedLocale)
  .then(() => {
    ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
      <React.StrictMode>
        <ErrorBoundary>
          <ThemeProvider defaultTheme="system">
            <I18nProvider i18n={i18n}>
              <UIProvider>
                <WorkspaceProvider>
                  <AssistantProvider>
                    <App />
                  </AssistantProvider>
                </WorkspaceProvider>
              </UIProvider>
            </I18nProvider>
          </ThemeProvider>
        </ErrorBoundary>
      </React.StrictMode>,
    );
  })
  .catch((error) => console.error("Startup failed:", error))
  .finally(() => void revealApp());
