export type Step = { id: string; seconds: number };
/** `share`: 0-1, for a step that counts how far it is itself. */
export type Running = { id: string; elapsed: number; share?: number };
export type Progress = { percent: number; left: number };

const MOST_BY_TIME = 0.95; // a step that takes longer than expected stands here until it is done

/** How far the work is, in seconds of work. `left` has the running step too. */
export function progressOf(done: { expected: number; took: number }, running: Running | null, left: Step[]): Progress {
  const seconds = (s: Step) => Math.max(0, s.seconds || 0);
  const now = left.find((s) => s.id === running?.id);
  const length = now ? seconds(now) : 0;
  const todo = left.reduce((sum, s) => sum + seconds(s), 0);
  const total = done.expected + todo;
  // What is still to do counts as on time: a short first part says little about the rest.
  const pace = total ? Math.min(3, Math.max(0.5, (done.took + todo) / total)) : 1;
  const share = !length ? 0 : running!.share ?? Math.min(MOST_BY_TIME, running!.elapsed / (length * pace));
  return {
    percent: total ? Math.min(99, Math.floor(((done.expected + share * length) / total) * 100)) : 0,
    left: Math.round((todo - share * length) * pace),
  };
}

export type Run = ReturnType<typeof newRun>;

/** One round of work as it is shown: more work may come up, but its percent never goes down. */
export function newRun() {
  const done = { expected: 0, took: 0 };
  let now: { step: Step; since: number; share?: number } | null = null;
  let shown = 0;
  return {
    start: (step: Step) => void (now = { step, since: Date.now() }),
    share: (share: number) => void (now && (now.share = share)),
    end(finished: boolean) {
      if (now && finished) {
        done.expected += now.step.seconds || 0;
        done.took += (Date.now() - now.since) / 1000;
      }
      now = null;
    },
    at(left: Step[]): Progress {
      const running = now && { id: now.step.id, elapsed: (Date.now() - now.since) / 1000, share: now.share };
      const progress = progressOf(done, running, left);
      shown = Math.max(shown, progress.percent);
      return { ...progress, percent: shown };
    },
  };
}
