import { useEffect, useState } from "react";
import { i18n } from "@lingui/core";
import { callSidecarShared } from "../services/sidecar";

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
  // A code add-on runs only once the user switched it on; what the editors offer is the enabled ones.
  enabled: boolean;
}

export interface AddonProblem {
  folder: string;
  error: string;
}

// The folders the last `addons_list` could not read, with the reason.
export let problems: AddonProblem[] = [];

let cached: Promise<Addon[]> | undefined;

// The add-ons found on this PC, asked once per session (the app restarts the sidecar's view on install/remove: call `reloadAddons`).
export function loadAddons(): Promise<Addon[]> {
  cached ??= callSidecarShared<{ addons: Addon[]; problems: AddonProblem[] }>("addons_list", { lang: i18n.locale }).then((reply) => {
    if (reply.success) {
      problems = reply.problems ?? [];
      return reply.addons;
    }
    cached = undefined; // a failed or cancelled ask is retried by the next screen
    return [];
  });
  return cached;
}

export const reloadAddons = () => {
  cached = undefined;
};

// The enabled add-ons of one kind ("voice", "clip-effect", ...); empty until the list arrives.
export function useAddons(kind: string): Addon[] {
  const [list, setList] = useState<Addon[]>([]);
  useEffect(() => {
    let live = true;
    void loadAddons().then((all) => live && setList(all.filter((a) => a.kind === kind && a.enabled)));
    return () => {
      live = false;
    };
  }, [kind]);
  return list;
}
