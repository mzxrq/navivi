import { useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { dialogButton, dialogInput } from "../../components/ui/Dialog";
import { Select } from "../../components/ui/Select";
import { GLOBAL_DICTIONARY_KEY } from "../../config/constants";
import { refreshWork } from "../../hooks/useBackgroundWork";
import { useUI } from "../../hooks/useUI";
import { useWorkspace } from "../../hooks/useWorkspace";
import { db } from "../../services/db";
import { type ReadingEntry, withReading } from "../../utils/autoReadings";

type Scope = "project" | "global";

/** How a word is said, for this project or all of them. A voice that says it is out of date with that, and is made again. */
export function MisreadWord() {
  const { settings, updateSettings, saveProject } = useWorkspace();
  const { showToast } = useUI();
  const [word, setWord] = useState("");
  const [reading, setReading] = useState("");
  const [scope, setScope] = useState<Scope>("project");
  const [added, setAdded] = useState<{ word: string; reading: string; scope: Scope }[]>([]);

  const ready = !!word.trim() && !!reading.trim();
  const add = async () => {
    if (!ready) return;
    const fix = { word: word.trim(), reading: reading.trim() };
    try {
      if (scope === "project") updateSettings({ pronunciation_dictionary: withReading(settings.pronunciation_dictionary ?? [], fix) });
      else {
        const shared = await db.appSettings.get<ReadingEntry[]>(GLOBAL_DICTIONARY_KEY);
        await db.appSettings.set(GLOBAL_DICTIONARY_KEY, withReading(shared ?? [], fix));
        await saveProject(undefined, undefined, undefined, false); // the project file has a copy, which the voices are made from
        void refreshWork();
      }
    } catch (e) {
      return showToast(t`Could not save this word: ${String(e instanceof Error ? e.message : e)}`, "error");
    }
    setAdded((all) => [...all.filter((f) => f.word !== fix.word), { ...fix, scope }]);
    setWord("");
    setReading("");
  };
  const onKeyDown = (e: React.KeyboardEvent) => e.key === "Enter" && !e.nativeEvent.isComposing && void add();

  return (
    <div className="mt-3 pt-3 border-t border-zinc-200 dark:border-white/5 space-y-2">
      <p className="text-[12px] text-zinc-500 dark:text-zinc-400">
        <Trans>Misread a word? Say how it should sound. It goes into the pronunciation dictionary and the voice is made again.</Trans>
      </p>
      <div className="flex items-center gap-2">
        <input value={word} onChange={(e) => setWord(e.target.value)} onKeyDown={onKeyDown} placeholder={t`Word (e.g. 三段壁)`} aria-label={t`Word`} className={`${dialogInput} min-w-0`} />
        <input value={reading} onChange={(e) => setReading(e.target.value)} onKeyDown={onKeyDown} placeholder={t`Reading (e.g. さんだんべき)`} aria-label={t`Reading`} className={`${dialogInput} min-w-0`} />
        <Select<Scope>
          value={scope}
          onChange={setScope}
          label={t`Where to save`}
          className="w-40 shrink-0"
          options={[
            { value: "project", label: t`This project` },
            { value: "global", label: t`All projects` },
          ]}
        />
        <button type="button" className={`${dialogButton.secondary} shrink-0`} disabled={!ready} onClick={() => void add()}>
          <Trans>Add</Trans>
        </button>
      </div>
      {added.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {added.map((f) => (
            <li key={f.word} className="h-6 px-2 leading-6 rounded-md bg-zinc-100 dark:bg-white/5 text-[12px] text-zinc-700 dark:text-zinc-200">
              {f.word} → {f.reading} <span className="text-[11px] text-zinc-400">{f.scope === "global" ? t`all projects` : t`this project`}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
