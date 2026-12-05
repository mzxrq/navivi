import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { convertFileSrc } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { useUI } from "../../../hooks/useUI";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { callSidecar } from "../../../services/sidecar";
import { Loader2, Mic, Pause, Play, Plus, Search, Trash2 } from "../icons";
import { inputClass, Row, secondaryButton } from "../SettingsParts";
import { Switch } from "../Switch";
import { useUpdateProject } from "./useUpdateProject";

export interface DictionaryEntry {
  word: string;
  reading: string;
  auto?: boolean;
  pitch?: string; // one H/L per mora of the reading
}

interface PronunciationTabProps {
  inEditor: boolean;
  dictScope: "project" | "global";
  setDictScope: (scope: "project" | "global") => void;
  globalDictionary: DictionaryEntry[];
  saveGlobalDictionary: (next: DictionaryEntry[]) => void;
}

/** The shared dictionary is loaded and saved by AppSettings, so leaving the tab cannot lose a pending save. */
export function PronunciationTab({ inEditor, dictScope, setDictScope, globalDictionary, saveGlobalDictionary }: PronunciationTabProps) {
  const { settings } = useWorkspace();
  const updateProject = useUpdateProject();
  const dictionary = settings.pronunciation_dictionary || [];
  const setDictionary = (next: typeof dictionary) =>
    updateProject({ pronunciation_dictionary: next });

  return (
    <>
      <p className="text-[12px] leading-relaxed text-zinc-500 dark:text-zinc-400">
        <Trans>
          Correct words or kanji that are read incorrectly by the AI
          voice. You can auto-extract entries from scripts by typing{" "}
          <code className="bg-zinc-100 dark:bg-zinc-800 px-1 rounded">
            漢字(よみがな)
          </code>{" "}
          in any narration script.
        </Trans>
      </p>

      {inEditor && (
        <div
          role="tablist"
          className="inline-flex p-0.5 rounded-lg bg-zinc-100 dark:bg-white/5"
        >
          {(
            [
              ["project", t`This project`],
              ["global", t`All projects`],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={dictScope === id}
              onClick={() => setDictScope(id)}
              className={`h-7 px-3 rounded-md text-[12px] font-medium transition-colors ${
                dictScope === id
                  ? "bg-white dark:bg-zinc-700 text-zinc-900 dark:text-zinc-100 shadow-sm"
                  : "text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {(!inEditor || dictScope === "global") && (
        <p className="text-[11px] text-zinc-400 -mt-1">
          <Trans>
            Words here apply to every project. A project's own entry
            for the same word wins.
          </Trans>
        </p>
      )}

      {inEditor && dictScope === "project" && (
        <Row
          title={t`Add place names automatically`}
          description={t`Scans the scripts for place names and adds their readings (marked auto). Turning it off removes the auto words.`}
        >
          <Switch
            checked={settings.auto_dictionary !== false}
            onChange={(v) =>
              updateProject(v ? { auto_dictionary: true } : { auto_dictionary: false, pronunciation_dictionary: dictionary.filter((e) => !e.auto) })
            }
            label={t`Add place names automatically`}
          />
        </Row>
      )}

      {inEditor && dictScope === "project" ? (
        <PronunciationEditor
          entries={dictionary}
          onChange={setDictionary}
        />
      ) : (
        <PronunciationEditor
          entries={globalDictionary}
          onChange={saveGlobalDictionary}
        />
      )}
    </>
  );
}

// Sounds in a reading, as pitch_accent.morae counts them: kana morae (a small ゃ/ゅ/ょ joins the kana before it)
// plus one per vowel group of a Latin word (y before a vowel is a consonant).
const moraCount = (reading: string) =>
  [...reading.replace(/[^ぁ-ヿ]/g, "")].filter((c) => !"ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ".includes(c)).length +
  (reading.toLowerCase().match(/[a-z']+/g) ?? []).reduce((n, w) => n + Math.max(1, (w.match(/(?:[aeiou]|y(?![aeiou]))+/g) ?? []).length), 0);

function PronunciationEditor({
  entries,
  onChange,
}: {
  entries: DictionaryEntry[];
  onChange: (next: DictionaryEntry[]) => void;
}) {
  const { settings } = useWorkspace();
  const { showToast } = useUI();
  const [listening, setListening] = useState<{ idx: number; state: "voicing" | "playing" } | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const press = useRef(0); // a take that arrives after Stop or another press is dropped
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  // A blank row (just added) stays in view while searching.
  const shown = entries
    .map((entry, idx) => ({ entry, idx }))
    .filter(({ entry }) => !q || !entry.word.trim() || [entry.word, entry.reading].some((s) => s.toLowerCase().includes(q)));
  useEffect(() => () => (press.current++, audio.current?.pause()), []);

  // Every press is a new take in the project's voice, spelled as a narration line spells the word.
  const listen = async (idx: number) => {
    const mine = ++press.current;
    audio.current?.pause();
    if (listening?.idx === idx) return setListening(null);
    const { word, reading } = entries[idx];
    setListening({ idx, state: "voicing" });
    const res = await callSidecar<{ path: string }>("tts_voice_preview", {
      tts: settings.tts ?? {},
      hardware: settings.hardware_spec_override,
      entry: { word, reading },
      new_take: true,
    });
    if (mine !== press.current) return;
    if (!res.success) {
      setListening(null);
      if (!res.cancelled) showToast(t`Could not voice that word: ${res.error}`, "error");
      return;
    }
    const a = new Audio(`${convertFileSrc(res.path)}?t=${Date.now()}`);
    a.onended = () => setListening((cur) => (cur?.idx === idx ? null : cur));
    audio.current = a;
    setListening({ idx, state: "playing" });
    a.play().catch(() => setListening(null));
  };

  return (
    <>
      {entries.length > 0 && (
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-zinc-400 pointer-events-none" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && query && (e.stopPropagation(), setQuery(""))}
            placeholder={t`Search words or readings`}
            aria-label={t`Search words or readings`}
            className={`${inputClass} w-full pl-8`}
          />
        </div>
      )}
      <div className="rounded-xl border border-zinc-200 dark:border-white/10 overflow-hidden">
        {entries.length > 0 ? (
          <>
            <div className="flex items-center gap-2 h-8 px-3 bg-zinc-50 dark:bg-white/3 border-b border-zinc-200 dark:border-white/10 text-[11px] font-medium text-zinc-500">
              <span className="flex-1">
                <Trans>Word / Kanji</Trans>
              </span>
              <span className="flex-1">
                <Trans>Reading (Furigana)</Trans>
              </span>
              <span className="w-20">
                <Trans>High/low</Trans>
              </span>
              <span className="w-16" />
            </div>
            <div className="divide-y divide-zinc-100 dark:divide-white/5">
              {shown.length === 0 && (
                <p className="py-6 text-center text-[12px] text-zinc-400">
                  <Trans>No words match "{query}".</Trans>
                </p>
              )}
              {shown.map(({ entry, idx }) => (
                <div
                  key={idx}
                  className="group flex items-center gap-2 px-2 py-1.5"
                >
                  <input
                    type="text"
                    placeholder={t`Word (e.g. 加太)`}
                    value={entry.word}
                    onChange={(e) => {
                      const next = [...entries];
                      next[idx] = { word: e.target.value, reading: next[idx].reading, pitch: next[idx].pitch };
                      onChange(next);
                    }}
                    className={`${inputClass} flex-1 border-transparent dark:border-transparent bg-transparent dark:bg-transparent hover:border-zinc-200 dark:hover:border-white/10`}
                  />
                  <input
                    type="text"
                    placeholder={t`Reading (e.g. かだ)`}
                    value={entry.reading}
                    onChange={(e) => {
                      const next = [...entries];
                      next[idx] = { word: next[idx].word, reading: e.target.value, pitch: next[idx].pitch };
                      onChange(next);
                    }}
                    className={`${inputClass} flex-1 border-transparent dark:border-transparent bg-transparent dark:bg-transparent hover:border-zinc-200 dark:hover:border-white/10`}
                  />
                  <input
                    type="text"
                    placeholder="LHHH"
                    value={entry.pitch ?? ""}
                    onChange={(e) => {
                      const pitch = e.target.value.toUpperCase().replace(/[^HL]/g, "");
                      onChange(entries.map((x, i) => (i === idx ? { word: x.word, reading: x.reading, ...(pitch ? { pitch } : {}) } : x)));
                    }}
                    title={
                      entry.pitch && entry.pitch.length !== moraCount(entry.reading)
                        ? t`The reading has ${moraCount(entry.reading)} sounds; give one H or L for each.`
                        : t`High/low pattern, one H or L per sound of the reading (かつらぎ: LHHH). The voice is taken again until it matches.`
                    }
                    className={`${inputClass} w-20 font-mono bg-transparent dark:bg-transparent ${
                      entry.pitch && entry.pitch.length !== moraCount(entry.reading)
                        ? "border-red-400 dark:border-red-500/70 text-red-600 dark:text-red-400"
                        : "border-transparent dark:border-transparent hover:border-zinc-200 dark:hover:border-white/10"
                    }`}
                  />
                  {entry.auto && (
                    <button
                      type="button"
                      onClick={() =>
                        onChange(entries.map((e, i) => (i === idx ? { word: e.word, reading: e.reading } : e)))
                      }
                      title={t`Reading guessed automatically. Click to keep it as yours: the voice is then always given this reading instead of guessing from the kanji.`}
                      className="shrink-0 px-1.5 py-0.5 rounded text-[10px] font-medium bg-sky-500/10 text-sky-600 dark:text-sky-400 hover:bg-sky-500/20"
                    >
                      <Trans>auto</Trans>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void listen(idx)}
                    disabled={!entry.word.trim() || (!!listening && listening.idx !== idx && listening.state === "voicing")}
                    aria-label={listening?.idx === idx ? t`Stop` : t`Listen (a new take each time)`}
                    title={listening?.idx === idx ? t`Stop` : t`Listen (a new take each time)`}
                    className={`flex items-center justify-center w-7 h-7 rounded-lg transition-colors disabled:opacity-40 ${
                      listening?.idx === idx ? "bg-navi/10 text-navi" : "text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5"
                    }`}
                  >
                    {listening?.idx === idx ? (
                      listening.state === "voicing" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Pause className="w-3.5 h-3.5" />
                    ) : (
                      <Play className="w-3.5 h-3.5" />
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      // An auto word would come back on the next scan, so removing one keeps it as written instead.
                      onChange(
                        entry.auto
                          ? entries.map((e, i) => (i === idx ? { word: e.word, reading: e.word } : e))
                          : entries.filter((_, i) => i !== idx),
                      )
                    }
                    aria-label={entry.auto ? t`Keep as written` : t`Remove`}
                    title={entry.auto ? t`Keep as written` : t`Remove`}
                    className="flex items-center justify-center w-7 h-7 rounded-lg text-zinc-400 opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-red-500 hover:bg-red-500/10 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </>
        ) : (
          <div className="py-10 text-center">
            <Mic className="w-6 h-6 mx-auto mb-2 text-zinc-300 dark:text-zinc-600" />
            <p className="text-[13px] text-zinc-600 dark:text-zinc-300">
              <Trans>No entries yet.</Trans>
            </p>
            <p className="text-[12px] text-zinc-400 mt-0.5">
              <Trans>
                Add words below or extract them from narration scripts.
              </Trans>
            </p>
          </div>
        )}
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => onChange([...entries, { word: "", reading: "" }])}
          className={secondaryButton}
        >
          <Plus className="w-3.5 h-3.5" /> <Trans>Add word</Trans>
        </button>

        {entries.some((e) => !e.reading && e.word) && (
          <button
            type="button"
            onClick={async () => {
              const emptyWords = entries
                .filter((e) => e.word && !e.reading)
                .map((e) => e.word);
              if (emptyWords.length === 0) return;

              const reply = await callSidecar<{
                readings: Record<string, string>;
              }>("get_furigana", emptyWords);
              if (!reply.success) {
                if (!reply.cancelled)
                  console.error("get_furigana failed:", reply.error);
                return;
              }
              onChange(
                entries.map((e) => ({
                  ...e,
                  reading:
                    !e.reading && reply.readings?.[e.word]
                      ? reply.readings[e.word]
                      : e.reading,
                })),
              );
            }}
            className={secondaryButton}
          >
            <Trans>Auto-fill readings</Trans>
          </button>
        )}
      </div>
    </>
  );
}
