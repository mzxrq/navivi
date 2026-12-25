import { useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronLeft, ChevronRight, Loader2, Pause, Play, RotateCcw } from "../../components/ui/icons";
import { raisedPill } from "../../components/ui/frame";
import { layout, movedBy, placedSounds, voiceKey, type PlacedSound, type TimelineData } from "./model";
import { moveSentence, moveSound, resetSentence, sentenceSpan, sentencesOn } from "./audio";
import { TimeField } from "./Inspector";
import { playRange, usePlaying } from "./player";
import type { Selection } from "./TimelinePane";

/** Voices pieces of a narration again (all with none), or null when it cannot be from here. */
export type VoiceRedo = { run: (pieces: number[]) => void; busy: boolean } | null;

const STEP = 0.1;
const near = (a: number) => +Math.abs(a).toFixed(2);

/** The sentences of a voice and where the picked one, or the whole voice, starts. */
export function VoiceSentences({ sound, sentence, timeline, commit, onSelect, redo }: {
  sound: PlacedSound; sentence?: number; timeline: TimelineData; commit: (t: TimelineData) => void; onSelect: (s: Selection) => void; redo: VoiceRedo;
}) {
  const playing = usePlaying();
  const [heard, setHeard] = useState<number>();
  const id = voiceKey(sound);
  const parts = placedSounds(timeline, layout(timeline).placed).filter((s) => voiceKey(s) === id).sort((a, b) => a.trimIn - b.trimIn);
  const said = parts.flatMap((part) => sentencesOn(part).map((i) => ({ i, part, ...part.sentences![i], ...sentenceSpan(part, i) }))).sort((a, b) => a.from - b.from);
  const picked = said.find((s) => s.i === sentence);
  const all = { from: said[0].from, to: Math.max(...said.map((s) => s.to)) };
  const rows = [{ i: undefined, text: t`Whole voice`, ...all }, ...said];
  const from = (picked ?? all).from;

  // A voice put on another clip has no place of its own there.
  const clip = timeline.segments.find((s) => s.id === sound.link?.clip);
  const shift = picked ? picked.part.shift ?? 0 : clip?.voiceFile && clip.voiceFile !== sound.label ? undefined : movedBy(parts[0], clip);
  const moveTo = (start: number) => commit(picked ? moveSentence(timeline, id, picked.i, start) : moveSound(timeline, parts[0].id, parts[0].globalStart + start - from));
  const away = shift === undefined ? 0 : near(shift);
  const takesSubtitle = timeline.subtitles.some((c) => {
    const part = parts.find((s) => s.id === c.voice);
    const mid = (c.start + c.end) / 2;
    return part && (!picked || (part === picked.part && mid >= picked.start && mid < picked.end));
  });
  const together = picked?.pieces ? said.filter((s) => s.i !== picked.i && s.pieces?.some((p) => picked.pieces!.includes(p))) : [];

  const listen = (i: number, span: { from: number; to: number }) => {
    setHeard(i);
    playRange(span.from, span.to);
  };

  return (
    <div className="space-y-2.5">
      <div className="max-h-72 space-y-1 overflow-y-auto custom-scrollbar">
        {rows.map((s) => {
          const on = picked?.i === s.i;
          const now = playing && heard === (s.i ?? -1);
          const length = (s.to - s.from).toFixed(1);
          return (
            <div key={s.i ?? -1} role="group" aria-label={s.text} className={`flex h-9 items-center rounded-[10px] pl-1 ${on ? "bg-navi text-on-accent" : "bg-tile"}`}>
              <button type="button" aria-label={now ? t`Pause` : t`Listen`} title={now ? t`Pause` : t`Listen`} onClick={() => (now ? playRange() : listen(s.i ?? -1, s))} className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${on ? "hover:bg-white/20" : "hover:bg-raised"}`}>
                {now ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              </button>
              <button type="button" aria-pressed={on} aria-label={s.text} title={s.text} onClick={() => onSelect({ type: "sound", id, sentence: s.i })} className="flex h-full min-w-0 flex-1 items-center gap-2 pl-1.5 pr-3 text-left text-[12px]">
                <span className="flex-1 truncate">{s.text}</span>
                <span className="shrink-0 tabular-nums">{t`${length} s`}</span>
              </button>
            </div>
          );
        })}
      </div>

      <div className="flex items-baseline justify-between gap-2 text-[12px] text-zinc-600 dark:text-zinc-300">
        <span>{t`Starts`}</span>
        {shift !== undefined && <span className="tabular-nums">{!away ? t`In its place` : shift < 0 ? t`${away} s earlier` : t`${away} s later`}</span>}
      </div>
      <div className="flex items-center gap-1.5">
        <button type="button" aria-label={t`${STEP} s earlier`} title={t`${STEP} s earlier`} onClick={() => moveTo(from - STEP)} className={`${raisedPill} size-9`}>
          <ChevronLeft className="h-4 w-4" />
        </button>
        <div className="min-w-0 flex-1">
          <TimeField label={t`Starts`} value={from} min={0} onCommit={moveTo} />
        </div>
        <button type="button" aria-label={t`${STEP} s later`} title={t`${STEP} s later`} onClick={() => moveTo(from + STEP)} className={`${raisedPill} size-9`}>
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
      {(takesSubtitle || !!away) && (
        <div className="flex min-h-7 items-center justify-between gap-2 text-[11px] text-zinc-500 dark:text-zinc-400">
          <span>{takesSubtitle && <Trans>Its subtitle moves with it.</Trans>}</span>
          {!!away && (
            <button type="button" className={`${raisedPill} h-7 px-3 text-[12px]`} onClick={() => commit(picked ? resetSentence(timeline, id, picked.i) : moveSound(timeline, parts[0].id, parts[0].globalStart - shift!))}>
              <Trans>Reset</Trans>
            </button>
          )}
        </div>
      )}

      {redo && (!picked || picked.pieces) && (
        <>
          {!!together.length && (
            <div className="text-[11px] text-zinc-500 dark:text-zinc-400">
              <p><Trans>These sentences were recorded together.</Trans></p>
              {together.map((s) => <p key={s.i} className="truncate" title={s.text}>{s.text}</p>)}
            </div>
          )}
          <button type="button" disabled={redo.busy} onClick={() => redo.run(picked?.pieces ?? [])} className={`${raisedPill} h-9 w-full text-[13px]`}>
            {redo.busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />}
            <Trans>Regenerate</Trans>
          </button>
        </>
      )}
    </div>
  );
}
