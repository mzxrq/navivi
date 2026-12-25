import { useEffect, useRef } from "react";

const WIDTH = 240;
const GIVE_UP_MS = 8000;
const SETTLE_MS = 200; // a clip being trimmed asks for its last picture only

const kept = new Map<string, Promise<HTMLCanvasElement | null>>();
let line: Promise<unknown> = Promise.resolve();

export function forgetStills() {
  kept.clear();
  line = Promise.resolve();
}

/** One picture of a video. One video is open at a time: a dozen at once froze the page for a second. */
export function clipStill(url: string, at: number): Promise<HTMLCanvasElement | null> {
  const key = `${url}#${at.toFixed(1)}`;
  const known = kept.get(key);
  if (known) return known;
  const still = line.then(() => take(url, at));
  line = still;
  kept.set(key, still);
  void still.then((picture) => {
    if (!picture && kept.get(key) === still) kept.delete(key);
  });
  return still;
}

function take(url: string, at: number): Promise<HTMLCanvasElement | null> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const finish = (picture: HTMLCanvasElement | null) => {
      window.clearTimeout(timer);
      video.removeAttribute("src");
      video.load(); // lets go of the file
      resolve(picture);
    };
    const timer = window.setTimeout(() => finish(null), GIVE_UP_MS);
    video.muted = true;
    video.preload = "auto";
    video.addEventListener("error", () => finish(null), { once: true });
    video.addEventListener("loadeddata", () => (video.currentTime = at), { once: true });
    video.addEventListener("seeked", () => {
      const picture = document.createElement("canvas");
      picture.width = WIDTH;
      picture.height = Math.round((WIDTH * (video.videoHeight || 9)) / (video.videoWidth || 16));
      picture.getContext("2d")?.drawImage(video, 0, 0, picture.width, picture.height);
      finish(picture);
    }, { once: true });
    video.src = url;
    video.load();
  });
}

/** A clip's picture; the one before stays until the new one is there. */
export function ClipStill({ url, at, className }: { url: string; at: number; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let wanted = true;
    const timer = window.setTimeout(async () => {
      const picture = await clipStill(url, at);
      const shown = canvas.current;
      if (!wanted || !picture || !shown) return;
      shown.width = picture.width;
      shown.height = picture.height;
      shown.getContext("2d")?.drawImage(picture, 0, 0);
    }, SETTLE_MS);
    return () => {
      wanted = false;
      window.clearTimeout(timer);
    };
  }, [url, at]);
  return <canvas ref={canvas} aria-hidden className={className} />;
}
