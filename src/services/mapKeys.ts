import { API_KEY_NAMES, type AppApiKeys } from "../utils/apiKeys";
import { call } from "./backend";

// The map service keys live in the OS credential store (src-tauri/src/secrets.rs), like the AI keys.
const entry = (name: string) => `map-key:${name}`;

export async function loadMapKeys(): Promise<AppApiKeys> {
  const out: AppApiKeys = {};
  for (const name of API_KEY_NAMES) {
    const value = await call("secret_get", { name: entry(name) });
    if (value) out[name] = value;
  }
  return out;
}

/** An empty key is removed. */
export async function saveMapKeys(keys: AppApiKeys): Promise<void> {
  for (const name of API_KEY_NAMES) {
    const value = keys[name]?.trim();
    await (value ? call("secret_set", { name: entry(name), value }) : call("secret_delete", { name: entry(name) }));
  }
}
