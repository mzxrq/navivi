import { useEffect, useState } from "react";
import { Trans } from "@lingui/react/macro";
import { join } from "@tauri-apps/api/path";
import { callSidecar } from "../../services/sidecar";
import { PageId, StopKind } from "./pageModel";

/** One frame of a page drawn by the video's own renderer from the editor's unsaved layout. */
export function PagePreview({ dir, page, layout, hud, kind, w, h }: { dir: string; page: PageId; layout: unknown; hud: unknown; kind: StopKind; w: number; h: number }) {
  const [image, setImage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drawing, setDrawing] = useState(true);
  const wanted = JSON.stringify({ page, layout, hud, kind });

  useEffect(() => {
    let live = true;
    setDrawing(true);
    const timer = setTimeout(async () => { // waits for the edits to settle: each frame starts Python and a browser
      try {
        const job_config = await join(dir, "job_config.json");
        const r = await callSidecar<{ image: string }>("layout_preview", { job_config, ...JSON.parse(wanted) });
        if (!live) return;
        setImage(r.success ? r.image : null);
        setError(r.success ? null : r.error);
      } catch (e) {
        if (live) setError(String(e));
      }
      if (live) setDrawing(false);
    }, 500);
    return () => { live = false; clearTimeout(timer); };
  }, [dir, wanted]);

  return (
    <div className="relative shadow-lg overflow-hidden bg-zinc-200 dark:bg-zinc-800" style={{ width: w, height: h }}>
      {image && <img src={image} alt="" className={`size-full ${drawing ? "opacity-60" : ""}`} />}
      {(drawing || error) && (
        <p role="status" className={`absolute left-3 bottom-2 px-1.5 py-0.5 rounded bg-white/85 dark:bg-zinc-900/80 text-[11px] ${error && !drawing ? "text-red-500" : "text-zinc-500"}`}>
          {drawing ? <Trans>Drawing the preview…</Trans> : error}
        </p>
      )}
    </div>
  );
}
