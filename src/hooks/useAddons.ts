import { useEffect, useState } from "react";
import { i18n } from "@lingui/core";
import { callSidecarShared } from "../services/sidecar";
import type { NarrationStyle } from "../services/narrationStyle";

// One field of an add-on's settings schema (docs/ADDON_PLAN.md section 3); the form is generated from it.
export type AddonSetting = { type: "number" | "text" | "switch" | "choice"; default?: unknown; min?: number; max?: number; step?: number; choices?: string[]; label?: string };

export interface Addon {
  id: string;
  name: string;
  version: string;
  kind: string;
  runsCode: boolean;
  settings: Record<string, AddonSetting>;
  builtin: boolean;
  layout?: string; // a theme's page layout template (layout.navilayout.json)
  style?: NarrationStyle; // a narration-style add-on's pack (style.json)
  // A code add-on runs only once the user switched it on; what the editors offer is the enabled ones.
  enabled: boolean;
}

export interface AddonProblem {
  folder: string;
  error: string;
}

// The folders the last `addons_list` could not read, with the reason.
export let problems: AddonProblem[] = [];

// Where installed add-ons live, from the last `addons_list`.
export let userDir = "";

let cached: Promise<Addon[]> | undefined;
let cachedLocale = "";
const listeners = new Set<() => void>();

// The add-ons found on this PC, asked once per session and language (after an install, remove or switch call `reloadAddons`).
export function loadAddons(): Promise<Addon[]> {
  if (cachedLocale !== i18n.locale) cached = undefined; // names and setting labels come translated
  cachedLocale = i18n.locale;
  cached ??= callSidecarShared<{ addons: Addon[]; problems: AddonProblem[]; userDir: string }>("addons_list", { lang: i18n.locale }).then((reply) => {
    if (reply.success) {
      userDir = reply.userDir ?? "";
      problems = reply.problems ?? [];
      return reply.addons;
    }
    cached = undefined; // a failed or cancelled ask is retried by the next screen
    return [];
  });
  return cached;
}

// Forgets the list and tells every mounted `useAddons` to ask again.
export const reloadAddons = () => {
  cached = undefined;
  listeners.forEach((refresh) => refresh());
};

// The enabled add-ons of one kind ("voice", "clip-effect", ...); empty until the list arrives.
export function useAddons(kind: string): Addon[] {
  const [list, setList] = useState<Addon[]>([]);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const refresh = () => setVersion((v) => v + 1);
    listeners.add(refresh);
    return () => void listeners.delete(refresh);
  }, []);
  useEffect(() => {
    let live = true;
    void loadAddons().then((all) => live && setList(all.filter((a) => a.kind === kind && a.enabled)));
    return () => {
      live = false;
    };
  }, [kind, version, i18n.locale]);
  return list;
}
