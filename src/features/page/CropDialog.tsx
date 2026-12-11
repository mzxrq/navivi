import { useEffect, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { join } from "@tauri-apps/api/path";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { callSidecar } from "../../services/sidecar";
import { Crop, MAX_ZOOM, PageId, Section } from "./pageModel";

const W = 560, H = (W * 9) / 16; // the picture a section is cut from is a 16:9 clip
const between = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 100) / 100;
const KEYS: Record<string, [number, number]> = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, -0.05], ArrowDown: [0, 0.05] };

/** The whole picture with the part the section shows lit: drag it to choose, zoom to make it smaller. */
export function CropDialog({ dir, page, section, onClose, onDone }: { dir?: string | null; page: PageId; section: Section; onClose: () => void; onDone: (crop: Crop | undefined) => void }) {
  const [crop, setCrop] = useState<Crop>(section.crop ?? { x: 0.5, y: 0.5, zoom: 1 });
  const [image, setImage] = useState<string | null>(null);
  const grab = useRef<{ px: number; py: number; crop: Crop } | null>(null);

  useEffect(() => {
    if (!dir) return;
    let live = true;
    (async () => {
      const job_config = await join(dir, "job_config.json");
      const r = await callSidecar<{ image: string }>("layout_preview", { job_config, page, source: section.kind });
      if (live && r.success) setImage(r.image);
    })().catch(() => {}); // without the picture the frame can still be placed
    return () => { live = false; };
  }, [dir, page, section.kind]);

  // the same cut ffmpeg makes (page_compose._fit): cover the box, then zoom
  const ratio = (section.w * 16) / (section.h * 9), source = 16 / 9;
  const w = (ratio < source ? ratio / source : 1) / crop.zoom;
  const h = (ratio > source ? source / ratio : 1) / crop.zoom;
  const move = (from: Crop, dx: number, dy: number) =>
    setCrop({ ...from, x: w < 1 ? between(from.x + dx / (1 - w)) : from.x, y: h < 1 ? between(from.y + dy / (1 - h)) : from.y });
  const zoom = (by: number) => setCrop((c) => ({ ...c, zoom: Math.min(MAX_ZOOM, Math.max(1, c.zoom + by)) }));

  return (
    <Dialog title={t`Choose crop area`} subtitle={t`Drag the lit area. The dimmed part is left out.`} width="w-[38rem]" onClose={onClose}
      footer={<>
        <button type="button" className={dialogButton.secondary} onClick={() => setCrop({ x: 0.5, y: 0.5, zoom: 1 })}><Trans>Reset</Trans></button>
        <button type="button" className={dialogButton.secondary} onClick={onClose}><Trans>Cancel</Trans></button>
        <button type="button" className={dialogButton.primary} onClick={() => onDone(crop.zoom === 1 && crop.x === 0.5 && crop.y === 0.5 ? undefined : crop)}><Trans>Done</Trans></button>
      </>}>
      <div className="flex flex-col items-center gap-3 py-1">
        <div className="relative overflow-hidden select-none bg-zinc-300 dark:bg-zinc-700" style={{ width: W, height: H }}>
          {image && <img src={image} alt="" draggable={false} className="size-full" />}
          <button type="button" aria-label={t`Crop area`}
            className="absolute border-2 border-white cursor-move touch-none shadow-[0_0_0_999px_rgba(0,0,0,0.55)] focus-visible:outline-2 focus-visible:outline-navi"
            style={{ left: crop.x * (1 - w) * W, top: crop.y * (1 - h) * H, width: w * W, height: h * H }}
            onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); grab.current = { px: e.clientX, py: e.clientY, crop }; }}
            onPointerMove={(e) => { const g = grab.current; if (g) move(g.crop, (e.clientX - g.px) / W, (e.clientY - g.py) / H); }}
            onPointerUp={() => { grab.current = null; }}
            onPointerCancel={() => { grab.current = null; }}
            onKeyDown={(e) => {
              const step = KEYS[e.key];
              if (!step) return;
              e.preventDefault();
              setCrop((c) => ({ ...c, x: between(c.x + step[0]), y: between(c.y + step[1]) }));
            }}
          />
        </div>
        <div className="flex items-center gap-2 text-[12px] text-zinc-600 dark:text-zinc-300">
          <button type="button" className={dialogButton.secondary} disabled={crop.zoom <= 1} onClick={() => zoom(-0.25)}><Trans>Zoom out</Trans></button>
          <span className="w-12 text-center tabular-nums">{Math.round(crop.zoom * 100)}%</span>
          <button type="button" className={dialogButton.secondary} disabled={crop.zoom >= MAX_ZOOM} onClick={() => zoom(0.25)}><Trans>Zoom in</Trans></button>
        </div>
        <p className="text-[11px] text-zinc-500"><Trans>This section uses the same area in every clip.</Trans></p>
      </div>
    </Dialog>
  );
}
