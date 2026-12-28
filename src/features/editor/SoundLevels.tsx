import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../hooks/useWorkspace";
import { Slider } from "../../components/ui/Slider";
import { Switch } from "../../components/ui/Switch";
import { patchSound } from "./audio";
import { keyedOf, patchKeyed, setValue, within } from "./keyed";
import { loudest } from "./KeyMarks";
import { usePlayerTime } from "./player";
import { cleanKey, forgetFailure, isOwn, useCleaned } from "./cleanAudio";
import { isVoice, type Sound, type TimelineData } from "./model";

const FADE_MOST = 5;
const percent = (v: number) => `${Math.round(v * 100)}%`;
const seconds = (v: number) => (v ? `${v.toFixed(1)} s` : "");

/** How loud sound `id` is and how it starts and ends; nothing when it is gone. */
export function SoundLevels({ timeline, id, commit, className = "" }: { timeline: TimelineData; id: string; commit: (t: TimelineData) => void; className?: string }) {
  const dir = useWorkspace().metadata.directory_path;
  const cleaned = useCleaned();
  const time = usePlayerTime();
  const s = timeline.sounds?.find((x) => x.id === id);
  if (!s) return null;
  const state = cleaned.get(cleanKey(dir, s.path));
  const on = !!s.clean && !state?.error;
  const k = s.keys?.volume?.length ? keyedOf(timeline, { type: "sound", id }) : null; // its volume is then the one at the playhead
  const patch = (change: Partial<Sound>) => commit(patchSound(timeline, id, change));
  const level = (name: string, key: "volume" | "fadeIn" | "fadeOut", max: number, step: number, say: (v: number) => string, label = name) => {
    const keyed = key === "volume" ? k : null;
    const value = keyed ? keyed.value("volume", within(keyed, time))[0] : (s[key] ?? 0);
    const set = (v: number) => (keyed ? commit(patchKeyed(timeline, keyed, setValue(keyed, "volume", [v], time))) : patch({ [key]: v || (key === "volume" ? 0 : undefined) }));
    return (
    <div className={`flex items-center gap-3 ${className}`}>
      <span className="w-20 shrink-0">{name}</span>
      <Slider label={label} className="min-w-0 flex-1" value={value} min={0} max={max} step={step} onCommit={(v) => set(+v.toFixed(2))} />
      <span className="w-9 shrink-0 text-right tabular-nums">{say(value)}</span>
    </div>
    );
  };
  return (
    <>
      {level(t`Volume`, "volume", loudest(s), 0.05, percent, s.role === "clip" ? t`Original sound volume` : undefined)}
      {level(t`Fade in`, "fadeIn", FADE_MOST, 0.1, seconds)}
      {level(t`Fade out`, "fadeOut", FADE_MOST, 0.1, seconds)}
      {isOwn(s) && (
        <div className={`flex items-center gap-3 ${className}`}>
          <span className="flex-1">{t`Noise reduction`}</span>
          {s.clean && !state && <span className="text-zinc-500 dark:text-zinc-400">{t`Generating`}</span>}
          <Switch checked={on} label={t`Noise reduction`} onChange={() => (forgetFailure(dir, s.path), patch({ clean: on ? undefined : true }))} />
        </div>
      )}
    </>
  );
}

/** The same in a menu, which stays open while the sounds change; of a clip with two sounds, both. */
export function SoundMenu({ ids, commit }: { ids: string[]; commit: (t: TimelineData) => void }) {
  const { timeline } = useWorkspace();
  const sounds = ids.flatMap((id) => timeline.sounds?.find((s) => s.id === id) ?? []);
  return (
    <div className="text-[13px] text-zinc-700 dark:text-zinc-200">
      {sounds.map((s) => (
        <div key={s.id}>
          {ids.length > 1 && <p className="px-2.5 pt-2 pb-0.5 text-[12px] font-medium">{isVoice(s) ? t`Narration` : s.role === "clip" ? t`Original sound` : s.label}</p>}
          <SoundLevels timeline={timeline} id={s.id} commit={commit} className="h-9 px-2.5" />
        </div>
      ))}
    </div>
  );
}
