import { createRoot } from "react-dom/client";
import { LEGACY_BOARD } from "../../src/features/editor/photoBoard";
import { PhotoBoardPreview } from "../../src/features/editor/PhotoBoardPreview";

const PIXEL = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
const sprite = (x: number) => ({ src: PIXEL, x, y: 100, w: 50, h: 50, angle: 3 });

/** Mounts the real preview, 2 s into a one-photo board, inside the app's own page. */
export function mount() {
  const el = document.createElement("div");
  el.id = "board-test";
  el.style.width = "320px";
  document.body.append(el);
  const spec = {
    size: [1280, 720] as [number, number],
    background: PIXEL,
    pieces: { photos: [sprite(100)], trails: [[sprite(200)]], stamp: [sprite(300)], powered_by: { footer: [], center: [] } },
    layers: LEGACY_BOARD,
  };
  createRoot(el).render(<PhotoBoardPreview spec={spec} layers={LEGACY_BOARD} time={2} />);
}
