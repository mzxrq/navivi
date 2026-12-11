import { t } from "@lingui/core/macro";
import { useEffect, useState } from "react";
import { hudWithTemplate } from "../../../features/page/pageModel";
import { useAddons } from "../../../hooks/useAddons";
import { db } from "../../../services/db";
import { ColorSwatches, hexToRgb, rgbToHex } from "../ColorSwatches";
import { ComboBox } from "../ComboBox";
import { Row, inputClass } from "../SettingsParts";

type Base = "light" | "dark";
export interface CustomTheme { id: number; name: string; base: Base; colors: Record<string, string>; mode_colors: Record<string, string> }
type Customs = CustomTheme[];

const KEY = "custom_hud_themes"; // app-wide: one set of Custom 1-6 for every project
const START_COUNT = 3; // more are added from the list
const blank = (id: number): CustomTheme => ({ id, name: `Custom ${id}`, base: "light", colors: {}, mode_colors: {} });
// The plain themes' own colors (services/hudtheme/themes/{light,dark}/theme.json): what a custom one starts from.
const BASE: Record<Base, { colors: Record<string, string>; mode_colors: Record<string, string> }> = {
  light: { colors: { panel: "#FFFFFF", ink: "#1A1A1A", accent: "#555555", pale: "#F5F5F5", muted: "#6B6B6B", primary: "#1A1A1A" }, mode_colors: { walking: "#1E6FC8", ferry: "#C73E24", driving: "#B25E09", airplane: "#6A4CB8" } },
  dark: { colors: { panel: "#111111", ink: "#FFFFFF", accent: "#3D3D3D", pale: "#161616", muted: "#BFBFBF", primary: "#FFFFFF" }, mode_colors: { walking: "#2F7FD6", ferry: "#C94A36", driving: "#B56A14", airplane: "#7E5CC8" } },
};

const fields = () => ({
  colors: [["panel", t`Banner`], ["ink", t`Text`], ["accent", t`Accent`], ["pale", t`Soft fill`], ["muted", t`Quiet text`], ["primary", t`Main line`]] as const,
  modes: [["walking", t`Walking`], ["ferry", t`Ferry`], ["driving", t`Driving`], ["airplane", t`Flying`]] as const,
});

/** What the project file carries for the picked theme: Python reads job_config, never the app's database. */
export function hudForTheme(hud: Record<string, unknown> | undefined, pick: string | number, customs: Customs) {
  const { custom: _c, palette: _p, ...rest } = hud ?? {};
  if (typeof pick === "string") return { ...rest, theme: pick };
  const c = customs.find((x) => x.id === pick);
  return { ...rest, theme: c?.base ?? "light", custom: pick, palette: { colors: c?.colors ?? {}, mode_colors: c?.mode_colors ?? {} } };
}

interface Props { hud?: Record<string, unknown>; theme: "light" | "dark"; onChange: (patch: Record<string, unknown>) => void }

/** The list entry a project's settings stand for: a custom theme's number, "light", "dark" or a theme add-on's id. */
export function pickedTheme(hud: Record<string, unknown> | undefined, theme: "light" | "dark"): string | number {
  if (typeof hud?.custom === "number") return hud.custom;
  const id = hud?.theme;
  if (typeof id === "string" && !["light", "dark", "auto", "classic"].includes(id)) return id;
  return (id ?? theme) === "dark" ? "dark" : "light";
}

/** Light (white base), Dark (black base), installed theme add-ons and Custom 1-6, whose colors are the user's and shared by every project. */
export function HudThemePicker({ hud, theme, onChange }: Props) {
  const [customs, setCustoms] = useState<Customs>(() => Array.from({ length: START_COUNT }, (_, i) => blank(i + 1)));
  useEffect(() => { db.appSettings.get<Customs>(KEY).then((v) => { if (Array.isArray(v) && v.length) setCustoms(v); }).catch(() => {}); }, []);

  const addons = useAddons("theme");
  const picked = pickedTheme(hud, theme);
  const pick = (next: string | number, all = customs) => {
    const base = typeof next === "number" ? all.find((x) => x.id === next)?.base ?? "light" : next === "dark" ? "dark" : "light";
    const layout = typeof next === "string" ? addons.find((a) => a.id === next)?.layout : undefined;
    const picked = hudForTheme(hud, next, all);
    onChange({ hud: layout ? hudWithTemplate(picked, layout) : picked, theme: base });
  };
  const save = (all: Customs) => {
    setCustoms(all);
    db.appSettings.set(KEY, all).catch((e) => console.error("Could not save the custom themes:", e));
  };
  const edit = (id: number, patch: (c: CustomTheme) => CustomTheme) => {
    const all = customs.map((c) => (c.id === id ? patch(c) : c));
    save(all);
    pick(id, all);
  };
  const add = () => {
    const id = Math.max(0, ...customs.map((c) => c.id)) + 1;
    const all = [...customs, blank(id)];
    save(all);
    pick(id, all);
  };

  const { colors, modes } = fields();
  const custom = typeof picked === "number" ? customs.find((c) => c.id === picked) ?? blank(picked) : null;
  const taken = [t`Light`, t`Dark`];
  // a list entry is found by its name, so an empty or repeated name gets its number
  const shown = (c: CustomTheme) => {
    const n = c.name.trim() || `Custom ${c.id}`;
    return taken.includes(n) || customs.some((o) => o.id < c.id && o.name.trim() === n) ? `${n} (${c.id})` : n;
  };
  // Installed themes, plus whatever the project already names (a built-in set by hand, or one since removed).
  const ids = addons.filter((a) => !a.builtin && a.id !== "light" && a.id !== "dark").map((a) => a.id);
  if (typeof picked === "string" && !["light", "dark", ...ids].includes(picked)) ids.push(picked);
  const names: [string, string | number][] = [[t`Light`, "light"], [t`Dark`, "dark"], ...customs.map((c) => [shown(c), c.id] as [string, number])];
  for (const id of ids) {
    const name = addons.find((a) => a.id === id)?.name ?? id;
    names.push([names.some(([n]) => n === name) ? `${name} (${id})` : name, id]);
  }
  const ADD = t`+ New theme`;
  const bases: [string, Base][] = [[t`White base`, "light"], [t`Black base`, "dark"]];
  const nameOf = <T,>(list: [string, T][], v: T) => list.find(([, id]) => id === v)?.[0] ?? "";
  const idOf = <T,>(list: [string, T][], name: string) => list.find(([n]) => n === name)?.[1];
  return (
    <>
      <Row title={t`Banner theme`} description={t`Light has a white base, Dark a black one. Custom themes are yours and kept for every project; add more from the list.`}>
        <ComboBox label={t`Banner theme`} value={nameOf(names, picked)} options={[...names.map(([n]) => n), ADD]}
          onChange={(n) => { if (n === ADD) return add(); const id = idOf(names, n); if (id !== undefined) pick(id); }} />
      </Row>
      {custom && typeof picked === "number" && (
        <>
          <Row title={t`Theme name`}>
            <input className={inputClass} value={custom.name} maxLength={24} aria-label={t`Theme name`}
              onChange={(e) => edit(picked, (c) => ({ ...c, name: e.target.value }))} />
          </Row>
          <Row title={t`Start from`}>
            <ComboBox label={t`Start from`} value={nameOf(bases, custom.base)} options={bases.map(([n]) => n)}
              onChange={(n) => { const b = idOf(bases, n); if (b) edit(picked, (c) => ({ ...c, base: b })); }} />
          </Row>
          {colors.map(([key, label]) => (
            <Row key={key} title={label}>
              <ColorSwatches color={hexToRgb(custom.colors[key] ?? BASE[custom.base].colors[key])} onChange={(c) => edit(picked, (x) => ({ ...x, colors: { ...x.colors, [key]: rgbToHex(c) } }))} />
            </Row>
          ))}
          {modes.map(([key, label]) => (
            <Row key={key} title={label}>
              <ColorSwatches color={hexToRgb(custom.mode_colors[key] ?? BASE[custom.base].mode_colors[key])} onChange={(c) => edit(picked, (x) => ({ ...x, mode_colors: { ...x.mode_colors, [key]: rgbToHex(c) } }))} />
            </Row>
          ))}
        </>
      )}
    </>
  );
}
