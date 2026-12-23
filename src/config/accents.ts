import type { I18n } from "@lingui/core";

export const ACCENTS = [
  { id: "navi", color: "#4287f5", on: "#ffffff" },
  { id: "emerald", color: "#10b981", on: "#0b0f1a" },
  { id: "violet", color: "#8b5cf6", on: "#ffffff" },
  { id: "amber", color: "#f59e0b", on: "#0b0f1a" },
  { id: "rose", color: "#f43f5e", on: "#ffffff" },
  { id: "pink", color: "#ff6dc7", on: "#0b0f1a" },
] as const;

export type AccentTheme = (typeof ACCENTS)[number]["id"];

const find = (id: AccentTheme) => ACCENTS.find((a) => a.id === id) ?? ACCENTS[0];
export const accentColor = (id: AccentTheme) => find(id).color;
/** Text color on a solid fill of the accent. */
export const onAccent = (id: AccentTheme) => find(id).on;

export function accentLabel(i18n: I18n, id: AccentTheme): string {
  switch (id) {
    case "navi": return i18n._("Navi Blue");
    case "emerald": return i18n._("Emerald");
    case "violet": return i18n._("Violet");
    case "amber": return i18n._("Amber");
    case "rose": return i18n._("Rose");
    case "pink": return i18n._("Pink");
  }
}
