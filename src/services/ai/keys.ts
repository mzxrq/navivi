import type { OnlineProvider } from "./providers";
import { call } from "../backend";

// Keys live in the OS credential store (src-tauri/src/secrets.rs), one per provider, and are not part of any project.
const name = (provider: OnlineProvider) => `ai-key:${provider}`;

export const AI_KEYS_CHANGED = "navivi-ai-keys-changed";
const changed = () => window.dispatchEvent(new Event(AI_KEYS_CHANGED));

export const getApiKey = (provider: OnlineProvider) => call("secret_get", { name: name(provider) });
export const saveApiKey = (provider: OnlineProvider, key: string) => call("secret_set", { name: name(provider), value: key.trim() }).then(changed);
export const deleteApiKey = (provider: OnlineProvider) => call("secret_delete", { name: name(provider) }).then(changed);
