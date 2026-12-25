import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { Trans } from "@lingui/react/macro";
import { Loader2 } from "../../../components/ui/icons";
import type { PlacedSegment } from "../model";
import { usePlayerTime } from "../player";
import { leavingStyle } from "../transitions";
import { liveFolderUrl, liveFrame, livePageUrl, pieceOf, walkOf, type LivePlan, type LiveWalk, type Rgb } from "./livePage";
import script from "./page.js?raw";

const ANSWER_MS = 15000;
const NEED_MS = 1000;
const SETTLE_MS = 200; // dragging the playhead over many walks loads only the one it stops on

interface PageProps {
  leg: number;
  plan: LivePlan;
  mapKey: string;
  color: Rgb;
  frame: number;
  ready: boolean;
  look: React.CSSProperties;
  zIndex: number;
  scale: number;
  onReady: () => void;
  onFailed: () => void;
  onGone: () => void;
}

function LivePage({ leg, plan, mapKey, color, frame, ready, look, zIndex, scale, onReady, onFailed, onGone }: PageProps) {
  const ref = useRef<HTMLIFrameElement>(null);
  const now = useRef({ color, frame, onReady, onFailed, onGone });
  now.current = { color, frame, onReady, onFailed, onGone };
  const [src] = useState(() => livePageUrl(plan, mapKey));
  const post = (message: object) => ref.current?.contentWindow?.postMessage(message, "*"); // a sandboxed page has no origin to name

  useEffect(() => {
    const late = window.setTimeout(() => now.current.onFailed(), ANSWER_MS);
    const hear = (e: MessageEvent) => {
      if (!ref.current || e.source !== ref.current.contentWindow) return;
      window.clearTimeout(late);
      if (e.data?.ready) now.current.onReady();
      else if (e.data?.failed) {
        console.warn("The live walk's page stopped:", e.data.failed);
        now.current.onFailed();
      }
    };
    window.addEventListener("message", hear);
    return () => {
      window.clearTimeout(late);
      window.removeEventListener("message", hear);
      now.current.onGone(); // loaded again later, it starts from nothing
    };
  }, []);

  const start = async () => {
    post({ script });
    try {
      const reply = await fetch(`${convertFileSrc(plan.path.replace(/\\/g, "/"))}?v=${plan.made}`);
      if (!reply.ok) throw new Error(String(reply.status));
      const text = await reply.text();
      post({ plan: text, base: liveFolderUrl(plan.path), frame: now.current.frame, color: now.current.color });
    } catch {
      now.current.onFailed();
    }
  };

  useEffect(() => {
    if (ready) post({ show: frame });
  }, [ready, frame]);
  useEffect(() => {
    if (ready) post({ color });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, color.join()]);

  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none" style={{ ...look, zIndex }} aria-hidden>
      <iframe
        ref={ref}
        data-leg={leg}
        title=""
        src={src}
        sandbox="allow-scripts"
        tabIndex={-1}
        onLoad={() => void start()}
        className="border-0 origin-top-left"
        style={{ width: plan.size[0], height: plan.size[1], transform: `scale(${scale / plan.size[0]})` }}
      />
    </div>
  );
}

interface LiveWalksProps {
  placed: PlacedSegment[];
  fades: number[];
  walks: LiveWalk[];
  mapKey: string;
  colorOf: (leg: number) => Rgb;
  // The walks whose page is on screen in place of their video; read by Preview's sync.
  live: React.RefObject<Set<number>>;
  onChange: () => void;
  // Walks whose plan or video is being made now.
  making: number[];
  // The walk on screen has another color than its video, and no plan to show it with.
  onNeed: (leg: number) => void;
}

/** The walks near the playhead as living maps over their video. */
export function LiveWalks({ placed, fades, walks, mapKey, colorOf, live, onChange, making, onNeed }: LiveWalksProps) {
  const time = usePlayerTime();
  const [loaded, setLoaded] = useState<number[]>([]);
  const [ready, setReady] = useState<ReadonlySet<number>>(new Set());
  const [failed, setFailed] = useState<ReadonlySet<number>>(new Set());
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const measure = () => setWidth(box.current?.clientWidth ?? 0);
    const seen = new ResizeObserver(measure);
    seen.observe(box.current!);
    measure();
    return () => seen.disconnect();
  }, []);

  // A walk made again has a new plan at the same place, and one that failed gets another chance.
  const plans = walks.map((w) => `${w.leg} ${w.plan?.path} ${w.plan?.made}`).join();
  const [before, setBefore] = useState(plans);
  if (before !== plans) {
    setBefore(plans);
    setFailed(new Set());
  }

  const index = Math.max(0, placed.filter((p) => time >= p.start).length - 1);
  const at = placed[index];
  const pieceAt = (i: number) => (placed[i] ? pieceOf(walks, placed[i].seg) : null);
  const here = pieceAt(index);
  const fade = fades[index] ?? 0;
  const local = at ? Math.max(0, time - at.start) : 0;
  const fading = fade > 0 && local < fade;
  const leaving = fading ? pieceAt(index - 1) : null;
  const next = placed.slice(index + 1).map((p) => pieceOf(walks, p.seg)?.leg).find((leg) => leg !== undefined && leg !== here?.leg);
  const wanted = [...new Set([here?.leg, leaving?.leg, next])].filter((leg): leg is number => leg !== undefined && !failed.has(leg)).slice(0, 2).sort((a, b) => a - b).join();

  useEffect(() => {
    const id = window.setTimeout(() => setLoaded(wanted ? wanted.split(",").map(Number) : []), SETTLE_MS);
    return () => window.clearTimeout(id);
  }, [wanted]);
  const pages = walks.filter((w) => w.plan && loaded.includes(w.leg) && !failed.has(w.leg)); // in walk order: a moved iframe would load again

  const isUp = (leg: number | undefined) => leg !== undefined && ready.has(leg) && pages.some((w) => w.leg === leg);
  const up = pages.map((w) => w.leg).filter(isUp).join();
  useLayoutEffect(() => {
    if ([...live.current].join() === up) return;
    live.current = new Set(up ? up.split(",").map(Number) : []);
    onChange();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [up]);
  useEffect(() => () => void (live.current = new Set()), [live]);

  const mark = (set: typeof setReady, leg: number, on: boolean) =>
    set((legs) => {
      const now = new Set(legs);
      if (on) now.add(leg);
      else now.delete(leg);
      return now;
    });

  const walk = at ? walkOf(walks, at.seg) : null;
  const wrong = !!walk && !isUp(walk.leg) && !(walk.recorded && walk.color.join() === colorOf(walk.leg).join());

  const need = wrong && !walk.plan ? walk.leg : null;
  useEffect(() => {
    if (need === null) return;
    const id = window.setTimeout(() => onNeed(need), NEED_MS);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [need]);

  return (
    <div ref={box} className="absolute inset-0 pointer-events-none">
      {pages.map((w) => {
        const isHere = here?.leg === w.leg;
        const isLeaving = !isHere && leaving?.leg === w.leg;
        const seg = isLeaving ? placed[index - 1].seg : at.seg;
        const piece = isLeaving ? leaving! : isHere ? here! : null;
        const look = !isUp(w.leg) || !piece ? { opacity: 0 } : isLeaving ? leavingStyle(seg.transition, local / fade) : { opacity: 1 };
        const first = placed.find((p) => pieceOf(walks, p.seg)?.leg === w.leg);
        return (
          <LivePage
            key={`${w.leg} ${w.plan!.path} ${w.plan!.made}`}
            leg={w.leg}
            plan={w.plan!}
            mapKey={mapKey}
            color={colorOf(w.leg)}
            frame={piece ? liveFrame(piece, seg, isLeaving ? Infinity : local) : first ? liveFrame(pieceOf(walks, first.seg)!, first.seg, 0) : 0}
            ready={ready.has(w.leg)}
            look={look}
            zIndex={isLeaving ? 2 : 1}
            scale={width}
            onReady={() => mark(setReady, w.leg, true)}
            onGone={() => mark(setReady, w.leg, false)}
            onFailed={() => {
              mark(setReady, w.leg, false);
              mark(setFailed, w.leg, true);
            }}
          />
        );
      })}
      {wrong && (walk.plan || making.includes(walk.leg)) && (
        <div role="status" className="absolute inset-0 flex items-center justify-center" style={{ zIndex: 3 }}>
          <span className="flex items-center gap-2 max-w-[80%] rounded-lg bg-black/70 px-3 py-2 text-[13px] text-white">
            {!failed.has(walk.leg) && <Loader2 className="w-4 h-4 animate-spin" />}
            {failed.has(walk.leg) ? <Trans>The live map could not be shown. Check the internet connection.</Trans> : <Trans>Generating</Trans>}
          </span>
        </div>
      )}
    </div>
  );
}
