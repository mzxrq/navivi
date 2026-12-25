/** `lane`: steps in different lanes are made at the same time, the ones without after them. */
export type Step = { id: string; seconds: number; lane?: string };
/** `share`: 0-1, for a step that counts how far it is itself. */
export type Running = { id: string; elapsed: number; share?: number };
export type Progress = { percent: number; left: number };

const MOST_BY_TIME = 0.95; // a step that takes longer than expected stands here until it is done

const seconds = (s: Step) => Math.max(0, s.seconds || 0);

/** How long these steps take together. */
export function secondsOf(steps: Step[]): number {
  const lanes: Record<string, number> = { "": 0 };
  for (const s of steps) lanes[s.lane ?? ""] = (lanes[s.lane ?? ""] ?? 0) + seconds(s);
  const { "": after, ...together } = lanes;
  return after + Math.max(0, ...Object.values(together));
}

/** How far the work is, in seconds of work. `left` has the running steps too. */
export function progressOf(done: { expected: number; took: number }, running: Running[], left: Step[]): Progress {
  const todo = left.reduce((sum, s) => sum + seconds(s), 0);
  const total = done.expected + todo;
  // What is still to do counts as on time: a short first part says little about the rest.
  const pace = total ? Math.min(3, Math.max(0.5, (done.took + todo) / total)) : 1;
  const rest = left.map((s) => {
    const now = running.find((r) => r.id === s.id);
    const share = !now || !seconds(s) ? 0 : now.share ?? Math.min(MOST_BY_TIME, now.elapsed / (seconds(s) * pace));
    return { ...s, seconds: seconds(s) * (1 - share) };
  });
  const undone = rest.reduce((sum, s) => sum + s.seconds, 0);
  return {
    percent: total ? Math.min(99, Math.floor(((total - undone) / total) * 100 + 1e-9)) : 0,
    left: Math.round(secondsOf(rest) * pace),
  };
}

export type Run = ReturnType<typeof newRun>;

/** One round of work as it is shown: more work may come up, but its percent never goes down. */
export function newRun() {
  const done = { expected: 0, took: 0 };
  const now = new Map<string, { step: Step; since: number; share?: number }>();
  let shown = 0;
  return {
    start: (step: Step) => void now.set(step.id, { step, since: Date.now() }),
    share: (share: number) => now.forEach((n) => (n.share = share)),
    /** Without an id: everything that is running. */
    end(finished: boolean, id?: string) {
      for (const [key, n] of id === undefined ? [...now] : [...now].filter(([k]) => k === id)) {
        if (finished) {
          done.expected += seconds(n.step);
          done.took += (Date.now() - n.since) / 1000;
        }
        now.delete(key);
      }
    },
    at(left: Step[]): Progress {
      const running = [...now.values()].map((n) => ({ id: n.step.id, elapsed: (Date.now() - n.since) / 1000, share: n.share }));
      const progress = progressOf(done, running, left);
      shown = Math.max(shown, progress.percent);
      return { ...progress, percent: shown };
    },
  };
}
