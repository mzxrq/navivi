// The add-on ids a project's own settings name: its HUD theme, its voice engine, an online AI provider (the "online-ai" writer) and "addon:<id>" photo moves.
// Derived from the project on every open, so there is no list in job_config.json to go stale.
import { isOnlineProvider } from "../services/ai/providers";

const BUILTIN_ENGINES = new Set(["kokoro"]);

export function requiredAddonIds(
  settings: { hud?: Record<string, unknown>; tts?: { engine?: string }; ai_provider?: string } | undefined,
  waypoints: { imagePans?: string[] }[],
): string[] {
  const ids = new Set<string>();
  const theme = settings?.hud?.theme;
  if (typeof theme === "string" && theme) ids.add(theme);
  const engine = settings?.tts?.engine;
  if (engine && !BUILTIN_ENGINES.has(engine)) ids.add(engine);
  if (isOnlineProvider(settings?.ai_provider)) ids.add("online-ai");
  for (const wp of waypoints) {
    for (const pan of wp.imagePans ?? []) if (pan?.startsWith("addon:")) ids.add(pan.slice(6));
  }
  return [...ids];
}

// Those ids no installed (and, for code add-ons, enabled) add-on answers to.
export const missingAddonIds = (required: string[], installed: { id: string; enabled: boolean }[]) =>
  required.filter((id) => !installed.some((a) => a.id === id && a.enabled));
