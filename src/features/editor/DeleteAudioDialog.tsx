import { type RefObject, useState } from "react";
import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { linkedSounds, removeClips } from "./audio";
import type { TimelineData } from "./model";

/** Deletes clips, asking first about the audio linked to them. `question` goes on the page. */
export function useClipDelete(timeline: RefObject<TimelineData>, commit: (t: TimelineData) => void) {
  const [asked, setAsked] = useState<string[] | null>(null);
  const answer = (ids: string[], audio: "delete" | "keep") => {
    setAsked(null);
    commit(removeClips(timeline.current, ids, audio));
  };
  const remove = (ids: string[]) => (linkedSounds(timeline.current, ids).length ? setAsked(ids) : answer(ids, "delete"));

  if (!asked) return { remove, question: null };
  const n = new Set(linkedSounds(timeline.current, asked).map((s) => s.link!.clip)).size;
  const one = asked.length === 1;
  const question = (
    <Dialog
      width="w-[420px]"
      onClose={() => setAsked(null)}
      title={<Trans>Delete the audio too?</Trans>}
      footer={
        <>
          <button type="button" autoFocus onClick={() => setAsked(null)} className={dialogButton.secondary}>
            <Trans>Cancel</Trans>
          </button>
          <button type="button" onClick={() => answer(asked, "keep")} className={dialogButton.secondary}>
            {one ? <Trans>Delete the clip only</Trans> : <Trans>Delete the clips only</Trans>}
          </button>
          <button type="button" onClick={() => answer(asked, "delete")} className={dialogButton.danger}>
            <Trans>Delete both</Trans>
          </button>
        </>
      }
    >
      <p className="text-[13px] text-zinc-600 dark:text-zinc-300">
        {one ? t`This clip has audio linked to it.` : plural(n, { one: "# clip has audio linked to it.", other: "# clips have audio linked to them." })}
      </p>
    </Dialog>
  );
  return { remove, question };
}
