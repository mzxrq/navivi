import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { inputClass, Row, Section } from "../SettingsParts";

export function ApiKeysTab() {
  const { settings, updateSettings } = useWorkspace();

  return (
    <Section title={t`Services`} hint={t`Saved on this PC only, never inside projects or shared files`}>
      <Row
        title={t`Mapbox`}
        description={t`Required for map rendering and 3D terrain`}
        stacked
      >
        <input
          type="text"
          value={settings.mapbox_api_key || ""}
          onChange={(e) =>
            updateSettings({ mapbox_api_key: e.target.value })
          }
          placeholder="pk.eyJ1..."
          spellCheck={false}
          className={`${inputClass} w-full text-[12px]`}
        />
      </Row>
      <Row
        title={t`OpenRouteService`}
        description={t`Required for driving and some hiking routes`}
        stacked
      >
        <input
          type="text"
          value={settings.ors_api_key || ""}
          onChange={(e) =>
            updateSettings({ ors_api_key: e.target.value })
          }
          placeholder={t`API key`}
          spellCheck={false}
          className={`${inputClass} w-full text-[12px]`}
        />
      </Row>
      <Row
        title={t`Mapillary`}
        description={t`Street photos at each turn of a walking leg`}
        stacked
      >
        <input
          type="text"
          value={settings.mapillary_api_key || ""}
          onChange={(e) =>
            updateSettings({ mapillary_api_key: e.target.value })
          }
          placeholder="MLY|..."
          spellCheck={false}
          className={`${inputClass} w-full text-[12px]`}
        />
      </Row>
    </Section>
  );
}
