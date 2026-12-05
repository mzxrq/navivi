import type { RefObject } from "react";
import { useEffect, useRef } from "react";
import type { MapRef } from "react-map-gl/mapbox";

/** The small picture of the map saved with the project. Returns a debounced "capture it again". */
export function useMapThumbnail(
  mapRef: RefObject<MapRef | null>,
  isContextLostRef: RefObject<boolean>,
  registerThumbnailGetter: (getter: () => Promise<string | null>) => void,
  contentCounts: [number, number, number],
) {
  const thumbnailCaptureTimeoutRef = useRef<ReturnType<
    typeof setTimeout
  > | null>(null);
  const thumbnailCanvasRef = useRef<HTMLCanvasElement | null>(null);

  // Saving must not depend on the debounced capture below: a save right after an edit (or right before quitting) would
  // write an old picture. The getter draws the map as it is now, on the next frame, and falls back to the last snapshot.
  const snapshotMap = (): Promise<void> =>
    new Promise((resolve) => {
      const map = mapRef.current?.getMap();
      if (!map || isContextLostRef.current) return resolve();
      const timer = setTimeout(resolve, 600);
      map.once("render", () => {
        clearTimeout(timer);
        const source = map.getCanvas();
        if (source.width && source.height) {
          const width = Math.min(640, source.width);
          const snap = thumbnailCanvasRef.current ?? document.createElement("canvas");
          snap.width = width;
          snap.height = Math.round((source.height / source.width) * width);
          try {
            snap.getContext("2d")?.drawImage(source, 0, 0, snap.width, snap.height);
            thumbnailCanvasRef.current = snap;
          } catch (error) {
            console.warn("Unable to capture map thumbnail:", error);
          }
        }
        resolve();
      });
      map.triggerRepaint();
    });

  useEffect(() => {
    registerThumbnailGetter(async () => {
      await snapshotMap();
      const snap = thumbnailCanvasRef.current;
      if (!snap) return null;
      try {
        return snap.toDataURL("image/png");
      } catch (e) {
        return null;
      }
    });
  }, [registerThumbnailGetter]);

  const captureMapThumbnail = () => {
    if (isContextLostRef.current) return;
    if (thumbnailCaptureTimeoutRef.current) {
      clearTimeout(thumbnailCaptureTimeoutRef.current);
    }
    thumbnailCaptureTimeoutRef.current = setTimeout(() => {
      const map = mapRef.current?.getMap();
      if (!map || isContextLostRef.current) return;
      map.once("render", () => {
        const source = map.getCanvas();
        if (!source.width || !source.height) return;
        const width = Math.min(640, source.width);
        const height = Math.round((source.height / source.width) * width);
        const snap =
          thumbnailCanvasRef.current ?? document.createElement("canvas");
        snap.width = width;
        snap.height = height;
        try {
          snap.getContext("2d")?.drawImage(source, 0, 0, width, height);
          thumbnailCanvasRef.current = snap;
        } catch (error) {
          console.warn("Unable to capture map thumbnail:", error);
        }
      });
      map.triggerRepaint();
    }, 1500);
  };

  useEffect(() => {
    return () => {
      if (thumbnailCaptureTimeoutRef.current) {
        clearTimeout(thumbnailCaptureTimeoutRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (contentCounts.some((n) => n > 0)) {
      captureMapThumbnail();
    }
  }, contentCounts);

  return captureMapThumbnail;
}
