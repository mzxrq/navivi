import { t } from "@lingui/core/macro";
import { useWorkspace } from "../../hooks/useWorkspace";
import { Slider } from "../../components/ui/Slider";
import { Check } from "../../components/ui/icons";
import { focusRing, mutedText } from "../../components/ui/frame";
import type { Segment, TimelineData } from "./model";
import { setAllTransitions, setTransition, type Transition } from "./transitions";
import { useClipTitle } from "./useClipTitle";

const row = `flex h-9 w-full items-center gap-2.5 rounded-[10px] px-2.5 text-left text-[13px] text-zinc-700 transition-colors hover:bg-raised dark:text-zinc-200 ${focusRing}`;

const transitionKinds = (): [Transition | "fade" | "none", string][] => [
  ["none", t`None`],
  ["fade", t`Fade`],
  ["black", t`Fade through black`],
  ["slide", t`Slide`],
  ["wipe", t`Wipe`],
];
const kindOf = (seg: Segment) => (seg.fadeIntoNext > 0 ? (seg.transition ?? "fade") : "none");
export const transitionName = (seg: Segment) => transitionKinds().find(([kind]) => kind === kindOf(seg))![1];

/** How clip `id` gives way to the next one; nothing for the last clip. */
export function TransitionFields({ timeline, id, commit }: { timeline: TimelineData; id: string; commit: (t: TimelineData) => void }) {
  const titleOf = useClipTitle();
  const at = timeline.segments.findIndex((s) => s.id === id);
  const [seg, next] = at < 0 ? [] : timeline.segments.slice(at, at + 2);
  if (!seg || !next) return null;
  const seconds = seg.fadeIntoNext;
  const now = kindOf(seg);
  const pick = (kind: Transition | "fade" | "none") => {
    if (kind === now) return;
    commit(setTransition(timeline, id, { kind: kind === "fade" || kind === "none" ? undefined : kind, seconds: kind === "none" ? 0 : seconds || 0.5 }));
  };
  const [a, b] = [titleOf(seg), titleOf(next)];
  return (
    <>
      <div role="group" aria-label={t`Transition`}>
        {transitionKinds().map(([kind, name]) => (
          <button key={kind} type="button" aria-pressed={kind === now} onClick={() => pick(kind)} className={`${row} ${kind === now ? "font-medium" : ""}`}>
            <span className="flex w-4 shrink-0 justify-center">{kind === now && <Check className="h-3.5 w-3.5 text-navi" />}</span>
            {name}
          </button>
        ))}
      </div>
      <div className="flex h-10 items-center gap-3 px-2.5 text-[13px] text-zinc-700 dark:text-zinc-200">
        <span className="shrink-0">{t`Length`}</span>
        <Slider
          label={t`Length`}
          className="min-w-0 flex-1"
          value={seconds || 0.5}
          min={0.1}
          max={2}
          step={0.1}
          disabled={now === "none"}
          onCommit={(v) => commit(setTransition(timeline, id, { kind: seg.transition, seconds: +v.toFixed(1) }))}
        />
        <span className="w-9 shrink-0 text-right tabular-nums">{seconds > 0 ? `${seconds.toFixed(1)} s` : ""}</span>
      </div>
      <button type="button" onClick={() => commit(setAllTransitions(timeline, { kind: seg.transition, seconds }))} className={row}>
        {t`Use between all clips`}
      </button>
      <p className={`px-2.5 pt-1 pb-1.5 text-[12px] ${mutedText}`}>{t`Between ${a} and ${b}`}</p>
    </>
  );
}

/** The same in a menu, which stays open while the video changes. */
export function TransitionMenu(p: { id: string; commit: (t: TimelineData) => void }) {
  return <TransitionFields {...p} timeline={useWorkspace().timeline} />;
}
