// The keyframes of the selected thing in its lane: diamonds, and for a sound the line of its volume.
import { t } from "@lingui/core/macro";
import { focusRing } from "../../components/ui/frame";
import { type Keyed, volumeAt } from "./keyed";
import { keyTimes } from "./keyframes";
import { isVoice, type PlacedSound } from "./model";
import { formatTime, player } from "./player";

/** How much taller the lane of the selected thing is. */
export const KEYS_H = 22;
export const loudest = (s: Pick<PlacedSound, "role" | "track">) => (isVoice(s) ? 1.5 : 1);

/** Where a volume is, down from the top of the lane; the block has 4 px above and under it. */
const down = (v: number, max: number) => `calc(4px + (100% - 8px) * ${1 - Math.min(1, v / max)})`;

interface KeyMarksProps {
  keyed: Keyed;
  pps: number;
  onDown: (e: React.PointerEvent, at: number) => void;
  onRemove: (at: number) => void;
}

export function KeyMarks({ keyed: k, pps, onDown, onRemove }: KeyMarksProps) {
  const max = k.type === "sound" ? loudest(k.item as PlacedSound) : 1;
  return keyTimes(k.keys).map((at) => {
    const time = k.global(at);
    if (time === undefined) return null; // cut off
    return (
      <button
        key={at}
        type="button"
        aria-label={t`Keyframe at ${formatTime(time)}`}
        onPointerDown={(e) => onDown(e, at)}
        onKeyDown={(e) => {
          if (e.key !== "Delete" && e.key !== "Backspace") return;
          e.stopPropagation(); // it would delete the whole item
          onRemove(at);
        }}
        onClick={(e) => e.detail === 0 && player.set({ time })} // from the keyboard; the mouse goes by onDown
        className={`absolute z-20 size-3 -translate-x-1/2 rotate-45 cursor-ew-resize rounded-[2px] border-2 border-white bg-navi shadow-sm dark:border-zinc-900 ${focusRing}`}
        style={{ left: time * pps, ...(k.type === "sound" ? { top: down(k.value("volume", time)[0], max), translate: "0 -50%" } : { bottom: 7 }) }}
      />
    );
  });
}

interface VolumeLineProps {
  sound: PlacedSound;
  pps: number;
  onDown: (e: React.PointerEvent) => void;
  onAdd: (e: React.MouseEvent) => void;
  onMenu: (e: React.MouseEvent) => void;
}

export function VolumeLine({ sound: s, pps, onDown, onAdd, onMenu }: VolumeLineProps) {
  const steps = s.keys?.volume?.length ? 80 : 1;
  const line = Array.from({ length: steps + 1 }, (_, i) => {
    const time = s.globalStart + (s.length * i) / steps;
    return `${i ? "L" : "M"}${(i / steps) * 100} ${(1 - Math.min(1, volumeAt(s, time) / loudest(s))) * 100}`;
  }).join("");
  return (
    <svg
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      className="pointer-events-none absolute bottom-1 top-1 z-10 overflow-visible"
      style={{ left: s.globalStart * pps, width: s.length * pps, height: "calc(100% - 8px)" }}
    >
      <path d={line} fill="none" className="stroke-navi" strokeWidth={2} vectorEffect="non-scaling-stroke" />
      <path
        data-volume-line
        d={line}
        fill="none"
        stroke="transparent"
        strokeWidth={12}
        vectorEffect="non-scaling-stroke"
        style={{ pointerEvents: "stroke", cursor: "ns-resize" }}
        onPointerDown={onDown}
        onDoubleClick={onAdd}
        onContextMenu={onMenu}
      >
        <title>{t`Drag the line to change the volume. Double-click to add a point.`}</title>
      </path>
    </svg>
  );
}
