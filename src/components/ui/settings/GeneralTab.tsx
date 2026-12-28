import { useLingui } from "@lingui/react";
import { t } from "@lingui/core/macro";
import { useUI } from "../../../hooks/useUI";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { dynamicActivate } from "../../../i18n";
import { Row, Section } from "../SettingsParts";
import { Select } from "../Select";
import { Switch } from "../Switch";
import { CardScopeSwitch } from "../../../features/editor/CardScopeSwitch";
import { useUpdateProject } from "./useUpdateProject";

export function GeneralTab() {
  const { settings, updateSettings } = useWorkspace();
  const { i18n } = useLingui();
  const { currentView } = useUI();
  const updateProject = useUpdateProject();
  const autoSaveInterval = settings.auto_save_interval ?? 3;

  return (
    <>
      <Section title={t`Application`}>
        <Row
          title={t`Language`}
          description={t`Choose your preferred language for the application`}
        >
          <Select
            label={t`Language`}
            value={i18n.locale}
            onChange={(newLocale) => {
              localStorage.setItem("navivi_locale", newLocale);
              dynamicActivate(newLocale);
            }}
            options={[
              { value: "en", label: "English" },
              { value: "ja", label: "日本語" },
            ]}
            className="w-40"
          />
        </Row>
        <Row
          title={t`Auto-save`}
          description={t`Controls auto save of editors that have unsaved changes`}
        >
          <Select
            label={t`Auto-save`}
            value={String(autoSaveInterval)}
            onChange={(v) => updateSettings({ auto_save_interval: parseInt(v) })}
            options={[
              { value: "0", label: t`Off` },
              { value: "3", label: t`3 seconds` },
              { value: "30", label: t`30 seconds` },
              { value: "60", label: t`1 minute` },
              { value: "600", label: t`10 minutes` },
            ]}
            className="w-40"
          />
        </Row>
        <Row title={t`Changes to cards`} description={t`Whether moving, sizing or animating a walk's card changes it on that walk or on every walk`}>
          <CardScopeSwitch className="w-48" />
        </Row>
        <Row
          title={t`AI features`}
          badge={<Badge tone="violet">{t`Ollama or online AI`}</Badge>}
          description={t`The assistant, Auto-Write script buttons and overview narration, in every project. Needs Ollama running locally, or an online provider set up in AI models.`}
        >
          <Switch
            checked={!!settings.ai_features_enabled}
            onChange={(v) => updateSettings({ ai_features_enabled: v })}
            label={t`AI features`}
          />
        </Row>
      </Section>

      {currentView === "editor" && (
        <Section
          title={t`This project`}
          hint={t`Saved with the project`}
        >
          <Row
            title={t`Fast render mode`}
            description={t`Skip AI voiceover synthesis and pop-up images during generation`}
          >
            <Switch
              checked={!!settings.skip_rich_media}
              onChange={(v) => updateProject({ skip_rich_media: v })}
              label={t`Fast render mode`}
            />
          </Row>
        </Section>
      )}
    </>
  );
}

function Badge({
  tone,
  children,
}: {
  tone: "violet" | "amber";
  children: React.ReactNode;
}) {
  const tones = {
    violet: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
    amber: "bg-amber-500/10 text-amber-700 dark:text-amber-400",
  };
  return (
    <span
      className={`h-4.5 px-1.5 inline-flex items-center rounded-md text-[10px] font-medium whitespace-nowrap ${tones[tone]}`}
    >
      {children}
    </span>
  );
}
