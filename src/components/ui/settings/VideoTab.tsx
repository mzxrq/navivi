import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../../hooks/useWorkspace";
import type { TextStyle, VideoTextLanguage } from "../../../types";
import { resolveCaptionStyle } from "../../../utils/textStyle";
import { CaptionPreview } from "../CaptionPreview";
import { CaptionStyleFields } from "../CaptionStyleFields";
import { Segmented } from "../Segmented";
import { Select } from "../Select";
import { inputClass, Row, Section } from "../SettingsParts";
import { StepButtons } from "../StepButtons";
import { Switch } from "../Switch";
import { useUpdateProject } from "./useUpdateProject";

export type VideoPart = "style" | "output" | "generation" | "subtitles";

/** The project's video settings; the Project tab draws them in two groups (`show`), everything by default. */
export function VideoTab({ show = ["style", "output", "generation", "subtitles"] }: { show?: VideoPart[] }) {
  const { settings } = useWorkspace();
  const updateProject = useUpdateProject();

  return (
    <>
      {show.includes("style") && (
        <Section title={t`Style`}>
          <Row
            title={t`Video style`}
            description={t`Walk the route: a walker travels the map and stops at each place. Whole route first: the whole route is shown and traced, stop-bys come last, and every stop-by gets its own stop in its leg. Route map: like Walk the route, but each stop's photo pops up big and slides over to that leg's distance and time. Each style has its own overview script; switching rewrites an automatic one.`}
          >
            <Segmented<"walk" | "course" | "map">
              value={settings.overview_style ?? "walk"}
              onChange={(v) => updateProject({ overview_style: v })}
              options={[
                { id: "walk", label: t`Walk the route` },
                { id: "course", label: t`Whole route first` },
                { id: "map", label: t`Route map` },
              ]}
              className="w-72"
            />
          </Row>
        </Section>
      )}

      {show.includes("output") && (
        <Section title={t`Output`}>
          <Row title={t`Target FPS`}>
            <NumberInput
              value={settings.fps || 60}
              onChange={(v) => updateProject({ fps: v })}
            />
          </Row>
          <Row
            title={t`Language of the text in the video`}
            description={t`Labels, route banners and cards drawn into the video. Auto follows the language the app was in when the project was last saved.`}
          >
            <Segmented<VideoTextLanguage>
              value={settings.video_text_language ?? "auto"}
              onChange={(v) => updateProject({ video_text_language: v })}
              options={[
                { id: "auto", label: t`Auto` },
                { id: "en", label: "English" },
                { id: "ja", label: "日本語" },
              ]}
              className="w-64"
            />
          </Row>
        </Section>
      )}

      {show.includes("generation") && (
        <Section title={t`Generation`}>
          <Row
            title={t`Quick export`}
            description={t`Skips asset review and automatically stitches & exports finished video`}
          >
            <Switch
              checked={!!settings.quick_export}
              onChange={(v) => updateProject({ quick_export: v })}
              label={t`Quick export`}
            />
          </Row>
          <Row
            title={t`Hardware mode`}
            description={t`Which pipeline to use when regenerating assets`}
          >
            <Select
              label={t`Hardware mode`}
              value={settings.hardware_spec_override || "auto"}
              onChange={(v) => updateProject({ hardware_spec_override: v as any })}
              options={[
                { value: "auto", label: t`Auto-Detect (Recommended)` },
                { value: "low", label: t`Low-spec Mode` },
                { value: "high", label: t`High-spec Mode` },
              ]}
              className="w-56"
            />
          </Row>
        </Section>
      )}

      {show.includes("subtitles") && (
        <CaptionStyleSection
          style={resolveCaptionStyle(settings)}
          onChange={(patch) =>
            updateProject({ caption_style: { ...(settings.caption_style ?? {}), ...patch } })
          }
        />
      )}
    </>
  );
}

function CaptionStyleSection({
  style,
  onChange,
}: {
  style: Required<TextStyle>;
  onChange: (patch: TextStyle) => void;
}) {
  return (
    <Section title={t`Subtitles`} hint={t`Every subtitle starts from this look`}>
      <div className="p-4 flex justify-center">
        <div className="w-full max-w-sm">
          <CaptionPreview style={style} />
        </div>
      </div>
      <CaptionStyleFields
        style={style}
        onChange={onChange}
        row={(key, label, control, hint) => (
          <Row key={key} title={label} description={hint}>
            <div className="w-64 flex justify-end">{control}</div>
          </Row>
        )}
      />
    </Section>
  );
}

function NumberInput({
  value,
  onChange,
}: {
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="relative w-24">
      <input
        type="number"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className={`${inputClass} w-full pr-6 text-right tabular-nums`}
      />
      <StepButtons onStep={(dir) => onChange((Number(value) || 0) + dir)} />
    </div>
  );
}
