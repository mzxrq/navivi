import { useLingui } from "@lingui/react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { convertFileSrc } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { MAP_PANEL_OPACITY, setMapPanelOpacity, useMapPanelOpacity } from "../../../hooks/useMapPanelOpacity";
import { useTheme } from "../../../hooks/useTheme";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { Check, MapPin, Monitor, Moon, Sun } from "../icons";
import { Row, secondaryButton, Section } from "../SettingsParts";
import { Slider } from "../Slider";
import { Switch } from "../Switch";
import { LogoSettings } from "./LogoSettings";
import { useUpdateProject } from "./useUpdateProject";

export function AppearanceTab() {
  const { settings } = useWorkspace();
  const { i18n } = useLingui();
  const { theme, setTheme, accentTheme, setAccentTheme } = useTheme();
  const mapPanelOpacity = useMapPanelOpacity();
  const updateProject = useUpdateProject();

  const markerSrc = (marker: string) =>
    marker.startsWith("/") && !marker.startsWith("/defaults/")
      ? convertFileSrc(marker)
      : marker.match(/^[a-zA-Z]:\\/)
        ? convertFileSrc(marker)
        : marker;

  return (
    <>
      <Section title={t`Interface`}>
        <Row title={t`Theme`}>
          <div className="flex items-center p-0.5 rounded-lg bg-zinc-100 dark:bg-white/5">
            {[
              { id: "light", icon: Sun, label: i18n._("Light") },
              { id: "dark", icon: Moon, label: i18n._("Dark") },
              {
                id: "system",
                icon: Monitor,
                label: i18n._("System"),
              },
            ].map((option) => (
              <button
                key={option.id}
                type="button"
                aria-pressed={theme === option.id}
                onClick={() => setTheme(option.id as any)}
                className={`flex items-center gap-1.5 h-7 px-2.5 rounded-md text-[12px] font-medium transition-colors ${
                  theme === option.id
                    ? "bg-white dark:bg-zinc-800 text-navi shadow-sm"
                    : "text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200"
                }`}
              >
                <option.icon className="w-3.5 h-3.5" /> {option.label}
              </button>
            ))}
          </div>
        </Row>
        <Row title={t`Map panel opacity`} info={t`How solid the elevation profile and the uphill/downhill key on the map are.`}>
          <div className="flex items-center gap-2">
            <Slider
              value={mapPanelOpacity}
              min={MAP_PANEL_OPACITY.min}
              max={MAP_PANEL_OPACITY.max}
              step={0.05}
              label={t`Map panel opacity`}
              onChange={setMapPanelOpacity}
              className="w-36"
            />
            <span className="w-10 text-right text-[12px] tabular-nums text-zinc-500 dark:text-zinc-400">
              {Math.round(mapPanelOpacity * 100)}%
            </span>
          </div>
        </Row>
        <Row title={t`Accent color`}>
          <div className="flex items-center gap-2">
            {[
              {
                id: "navi",
                color: "#4287f5",
                label: i18n._("Navi Blue"),
              },
              {
                id: "emerald",
                color: "#10b981",
                label: i18n._("Emerald"),
              },
              {
                id: "violet",
                color: "#8b5cf6",
                label: i18n._("Violet"),
              },
              {
                id: "amber",
                color: "#f59e0b",
                label: i18n._("Amber"),
              },
              { id: "rose", color: "#f43f5e", label: i18n._("Rose") },
            ].map((swatch) => {
              const selected = accentTheme === swatch.id;
              return (
                <button
                  key={swatch.id}
                  type="button"
                  onClick={() => setAccentTheme(swatch.id as any)}
                  title={swatch.label}
                  aria-label={swatch.label}
                  aria-pressed={selected}
                  style={{ backgroundColor: swatch.color }}
                  className={`w-6 h-6 rounded-full flex items-center justify-center transition ring-offset-2 ring-offset-white dark:ring-offset-zinc-900 ${
                    selected
                      ? "ring-2 ring-zinc-900/25 dark:ring-white/40"
                      : "hover:scale-110"
                  }`}
                >
                  {selected && (
                    <Check
                      className="w-3.5 h-3.5 text-white"
                      strokeWidth={3}
                    />
                  )}
                </button>
              );
            })}
          </div>
        </Row>
      </Section>

      <Section title={t`Map`}>
        <Row
          title={t`Route marker`}
          description={`${t`Default marker for all waypoints. Can be overridden per-stop.`} ${t`Your own image is also drawn as the pin in the video; the built-in icons show on the map only.`}`}
          stacked
        >
          <div className="flex items-center gap-2 flex-wrap">
            <MarkerTile
              selected={!settings.routeMarker}
              onClick={() => updateProject({ routeMarker: "" })}
              label={t`Default pin`}
            >
              <MapPin className="w-4.5 h-4.5 text-zinc-400" />
            </MarkerTile>
            {[
              "/defaults/markers/map_pin.svg",
              "/defaults/markers/walking.svg",
              "/defaults/markers/car.svg",
            ].map((preset) => (
              <MarkerTile
                key={preset}
                selected={settings.routeMarker === preset}
                onClick={() => updateProject({ routeMarker: preset })}
                label={preset.split("/").pop()!.replace(".svg", "")}
              >
                <img
                  src={preset}
                  alt=""
                  className="w-6 h-6 object-contain"
                />
              </MarkerTile>
            ))}
            {settings.routeMarker &&
              !settings.routeMarker.startsWith("/defaults/") && (
                <MarkerTile
                  selected
                  onClick={() => {}}
                  label={t`Custom Marker`}
                >
                  <img
                    src={markerSrc(settings.routeMarker)}
                    alt=""
                    className="w-6 h-6 object-contain"
                  />
                </MarkerTile>
              )}
            <button
              type="button"
              onClick={async () => {
                const selected = await open({
                  multiple: false,
                  filters: [
                    {
                      name: "Images",
                      extensions: ["svg", "png", "jpg", "jpeg"],
                    },
                  ],
                });
                if (selected && typeof selected === "string") {
                  updateProject({ routeMarker: selected });
                }
              }}
              className={`${secondaryButton} ml-1`}
            >
              <Trans>Choose file…</Trans>
            </button>
          </div>
        </Row>
        <Row
          title={t`Elevation heatmap`}
          description={t`Color the route by steepness, using the GPX elevation or 3D terrain`}
        >
          <Switch
            checked={!!settings.show_route_heatmap}
            onChange={(v) => updateProject({ show_route_heatmap: v })}
            label={t`Elevation heatmap`}
          />
        </Row>
        <Row
          title={t`Street photos at turns`}
          description={t`Show a Mapillary street photo at each turn of a walking leg (needs a Mapillary key)`}
        >
          <Switch
            checked={!!settings.street_photos_at_turns}
            onChange={(v) => updateProject({ street_photos_at_turns: v })}
            label={t`Street photos at turns`}
          />
        </Row>
      </Section>

      <LogoSettings />
    </>
  );
}

function MarkerTile({
  selected,
  onClick,
  label,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      aria-pressed={selected}
      className={`w-10 h-10 rounded-lg border flex items-center justify-center transition-colors ${
        selected
          ? "border-navi bg-navi/10 ring-2 ring-navi/20"
          : "border-zinc-200 dark:border-white/10 hover:bg-zinc-50 dark:hover:bg-white/5"
      }`}
    >
      {children}
    </button>
  );
}
