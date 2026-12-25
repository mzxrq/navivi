import { useEffect, useSyncExternalStore } from "react";
import { t } from "@lingui/core/macro";
import { useUI } from "../../hooks/useUI";
import { callSidecarUtility } from "../../services/sidecar";
import { isSong, isVoice, type HeardSound, type Sound, type TimelineData } from "./model";

type Cleaned = ReadonlyMap<string, { file?: string; error?: string }>;

/** What became of the recordings with noise reduction; one that is not here is still being cleaned. */
let known: Cleaned = new Map();
const asked = new Set<string>();
const listeners = new Set<() => void>();
const say = (next: Cleaned) => {
  known = next;
  listeners.forEach((l) => l());
};
const listen = (l: () => void) => (listeners.add(l), () => void listeners.delete(l));

export const cleanKey = (dir: string, path: string) => `${dir}|${path}`;
export const useCleaned = () => useSyncExternalStore(listen, () => known);
/** Recorded by the user: neither a generated voice nor a song. */
export const isOwn = (s: Pick<Sound, "role">) => !isVoice(s) && !isSong(s);

/** So that switching it on tries again. */
export function forgetFailure(dir: string, path: string) {
  const key = cleanKey(dir, path);
  if (!known.get(key)?.error) return;
  asked.delete(key);
  say(new Map([...known].filter(([k]) => k !== key)));
}

/** The sounds with the file that plays: the cleaned one once it is there. */
export const asHeard = (sounds: HeardSound[], cleaned: Cleaned, dir: string): HeardSound[] =>
  sounds.map((s) => ({ ...s, path: (s.clean && cleaned.get(cleanKey(dir, s.path))?.file) || s.path }));

/** Has the recordings with noise reduction cleaned, and all of them looked at again when the editor opens: a file may have been replaced. */
export function useCleanAudio(dir: string, timeline: TimelineData): Cleaned {
  const { showToast } = useUI();
  const cleaned = useCleaned();
  const wanted = JSON.stringify([...new Set((timeline.sounds ?? []).filter((s) => s.clean).map((s) => s.path))]);
  useEffect(() => {
    asked.clear();
    if (known.size) say(new Map());
  }, [dir]);
  useEffect(() => {
    const sources = (JSON.parse(wanted) as string[]).filter((p) => !asked.has(cleanKey(dir, p)));
    if (!dir || !sources.length) return;
    sources.forEach((p) => asked.add(cleanKey(dir, p)));
    void callSidecarUtility<{ files: Record<string, string>; errors: Record<string, string> }>("clean_audio", { project: dir, sources }).then((reply) => {
      const next = new Map(known);
      for (const p of sources) {
        const file = reply.success ? reply.files[p] : undefined;
        const error = file ? undefined : reply.success ? reply.errors[p] : reply.error;
        next.set(cleanKey(dir, p), { file, error });
        if (error) showToast(t`The noise could not be reduced: ${error}`, "error");
      }
      say(next);
    });
  }, [dir, wanted, cleaned]);
  return cleaned;
}
