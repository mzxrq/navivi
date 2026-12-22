import { useRef } from "react";
import { t } from "@lingui/core/macro";

const STEP = 20;

interface VideoSizeBarProps {
  height: number; // the timeline's height now, px
  onResize: (height: number | null, done: boolean) => void; // null = automatic; `done` = remember it
}

/** The bar between the video and the timeline: drag, or arrow keys; a double-click makes the size automatic again. */
export function VideoSizeBar({ height, onResize }: VideoSizeBarProps) {
  const drag = useRef<{ y: number; height: number } | null>(null);
  const sizeAt = (e: React.PointerEvent) => drag.current!.height + drag.current!.y - e.clientY;
  return (
    <div
      role="separator"
      aria-orientation="horizontal"
      aria-label={t`Drag to resize the video`}
      title={t`Drag to resize the video`}
      aria-valuenow={height}
      tabIndex={0}
      className="group/bar shrink-0 h-1.5 flex items-center justify-center cursor-row-resize touch-none border-t border-zinc-200 dark:border-white/5 bg-zinc-50 dark:bg-[#09090b] hover:bg-navi/20 focus-visible:bg-navi/30 outline-none transition-colors"
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { y: e.clientY, height };
      }}
      onPointerMove={(e) => drag.current && onResize(sizeAt(e), false)}
      onPointerUp={(e) => {
        if (drag.current && e.clientY !== drag.current.y) onResize(sizeAt(e), true);
        drag.current = null;
      }}
      onPointerCancel={() => (drag.current = null)}
      onDoubleClick={() => onResize(null, true)}
      onKeyDown={(e) => {
        if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
        e.preventDefault();
        e.stopPropagation(); // the editor's own arrow keys move a selected banner
        onResize(height + (e.key === "ArrowUp" ? STEP : -STEP), true);
      }}
    >
      <span className="w-10 h-0.5 rounded-full bg-zinc-300 dark:bg-zinc-700 group-hover/bar:bg-navi" />
    </div>
  );
}
