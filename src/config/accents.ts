import type { I18n } from "@lingui/core";

export const ACCENTS = [
  { id: "navi", color: "#4287f5" },
  { id: "emerald", color: "#10b981" },
  { id: "violet", color: "#8b5cf6" },
  { id: "amber", color: "#f59e0b" },
  { id: "rose", color: "#f43f5e" },
  { id: "pink", color: "#ffabdf" },
] as const;

export type AccentTheme = (typeof ACCENTS)[number]["id"];

export const accentColor = (id: AccentTheme) => ACCENTS.find((a) => a.id === id)?.color ?? ACCENTS[0].color;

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

const channel = (v: number) => {
  const c = v / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};

/** Text color for a solid accent fill: dark on light accents (pink), white on the rest. */
export function onAccentColor(hex: string): string {
  const n = parseInt(hex.slice(1), 16);
  const luminance = 0.2126 * channel(n >> 16) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
  return luminance > 0.18 ? "#0b0f1a" : "#ffffff";
}
