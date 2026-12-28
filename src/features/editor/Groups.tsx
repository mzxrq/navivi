import { type ReactNode, useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { ChevronRight } from "../../components/ui/icons";
import { focusRing, mutedText } from "../../components/ui/frame";

// The open group of each kind of panel: it stays the same from one title (clip, banner) to the next.
let open = { title: "look", clip: "trim", banner: "position", card: "card" };
type Panel = keyof typeof open;
const listeners = new Set<() => void>();
const subscribe = (fn: () => void) => (listeners.add(fn), () => void listeners.delete(fn));

export function showGroup(panel: Panel, id: string) {
  open = { ...open, [panel]: id };
  listeners.forEach((fn) => fn());
}

/** Settings that fold away; one group of a panel is open at a time, a closed one shows `summary`. */
export function Group({ panel, id, title, summary, children }: { panel: Panel; id: string; title: string; summary?: string; children: ReactNode }) {
  const isOpen = useSyncExternalStore(subscribe, () => open[panel]) === id;
  const section = useRef<HTMLElement>(null);
  const wasOpen = useRef(isOpen);
  // The group that closes above it moves it up, out of a low panel.
  useLayoutEffect(() => {
    const opened = isOpen && !wasOpen.current;
    wasOpen.current = isOpen;
    if (!opened) return;
    section.current?.scrollIntoView?.({ block: "nearest" });
    section.current?.querySelector("h4")?.scrollIntoView?.({ block: "nearest" });
  }, [isOpen]);
  return (
    <section ref={section}>
      <h4>
        <button type="button" aria-expanded={isOpen} onClick={() => showGroup(panel, isOpen ? "" : id)} className={`flex h-10 w-full items-center gap-2 rounded-lg text-left text-[13px] font-semibold text-zinc-800 dark:text-zinc-100 ${focusRing}`}>
          <ChevronRight className={`w-4 h-4 shrink-0 transition-transform motion-reduce:transition-none ${isOpen ? "rotate-90" : ""}`} />
          <span className="flex-1">{title}</span>
          {!isOpen && summary && <span className={`truncate text-[12px] font-normal tabular-nums ${mutedText}`}>{summary}</span>}
        </button>
      </h4>
      {isOpen && <div className="space-y-3 pt-1 pb-4">{children}</div>}
    </section>
  );
}

/** Groups that belong together, with a line under them. */
export const GroupList = ({ children }: { children: ReactNode }) => <div className="border-b border-zinc-200 px-4 py-1.5 dark:border-white/10">{children}</div>;
