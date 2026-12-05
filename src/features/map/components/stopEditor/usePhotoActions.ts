import { t } from "@lingui/core/macro";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { useEffect, useRef, useState } from "react";
import { useUI } from "../../../../hooks/useUI";
import { useWorkspace } from "../../../../hooks/useWorkspace";
import { isHeic, PHOTO_EXTENSIONS, preparePhotos } from "../../../../services/imageImport";
import { downloadPhotos, findPlacePhotos } from "../../../../services/placePhotos";
import { MAX_PHOTOS_PER_STOP, photoSource, sourceHost, withCredit, withFoundPhotos } from "../../../../utils/photoCredits";

export const MAX_IMAGES = MAX_PHOTOS_PER_STOP;

/** A stop's photos: adding, finding, ordering and removing them. Held by the editor, so a lookup keeps its spinner
 * across a tab switch. */
export function usePhotoActions(wpId: string) {
  const { waypoints, updateWaypoint, setIsDirty } = useWorkspace();
  const { showToast } = useUI();
  const [findingPhotos, setFindingPhotos] = useState(false);
  const photoAbortRef = useRef<AbortController | null>(null);
  // These run only from the open editor, where the stop exists.
  const wp = waypoints.find((w) => w.id === wpId)!;
  const latestWp = useRef(wp);
  latestWp.current = wp;
  const wpImages = wp?.images || [];
  const imagePans = wp?.imagePans || [];
  const imageAi = wp?.imageAi || [];

  useEffect(() => {
    return () => photoAbortRef.current?.abort(); // a lookup for the stop that was just left must not add photos to it later
  }, [wpId]);

  const handleImageSelect = async () => {
    try {
      const selected = await open({
        multiple: true,
        filters: [{ name: "Images", extensions: ["svg", ...PHOTO_EXTENSIONS] }],
      });
      let picked = Array.isArray(selected) ? selected : selected ? [selected] : [];
      if (picked.length === 0) return;
      if (picked.some(isHeic)) {
        showToast(t`Converting iPhone photos...`, "info");
        try {
          const prepared = await preparePhotos(picked);
          picked = prepared.paths;
          if (prepared.failed.length > 0) showToast(t`Some photos could not be converted and were skipped.`, "warning");
        } catch (e: any) {
          showToast(e?.message ?? t`Could not convert the iPhone photos.`, "error");
          picked = picked.filter((p) => !isHeic(p));
        }
        if (picked.length === 0) return;
      }
      updateWaypoint(wp.id, {
        images: [...wpImages, ...picked].slice(0, MAX_IMAGES),
        imagePans: [...imagePans, ...picked.map(() => "none")].slice(0, MAX_IMAGES),
        imageAi: [...imageAi, ...picked.map(() => false)].slice(0, MAX_IMAGES),
      });
    } catch (e) {
      console.error(e);
    }
  };

  // Free photos of this place from Wikimedia Commons go into the empty photo slots; the ones already there are left alone.
  const findOnline = async () => {
    if (findingPhotos) return;
    photoAbortRef.current?.abort();
    const controller = new AbortController();
    photoAbortRef.current = controller;
    setFindingPhotos(true);
    try {
      const room = MAX_IMAGES - wpImages.length;
      const candidates = await findPlacePhotos({ name: wp.name, lat: wp.lat, lng: wp.lng }, { limit: room, signal: controller.signal });
      const saved = await downloadPhotos(candidates, controller.signal);
      const current = latestWp.current ?? wp;
      const patch = withFoundPhotos(current, saved, MAX_IMAGES);
      if (!patch) {
        showToast(t`No free photos of this place were found.`, "info");
        return;
      }
      updateWaypoint(wp.id, patch);
      setIsDirty(true);
      showToast(t`Added ${saved.length} photos from Wikimedia Commons. Check that they show the right place.`, "success");
    } catch (e: any) {
      if (!controller.signal.aborted) showToast(t`Could not look for photos: ${e?.message ?? e}`, "error");
    } finally {
      setFindingPhotos(false);
    }
  };

  // The page a downloaded photo came from (Windows notes it on the file), kept as the credit's link; the name is the user's to type.
  const findSource = async (img: string) => {
    const origin = await invoke<[string | null, string | null]>("photo_origin", { path: img }).catch(() => [null, null] as [null, null]);
    const url = photoSource(origin);
    if (url) {
      // A starting credit to edit: the license is not on the file, so it is a guess to check on the page.
      const text = wp.imageCredits?.[img]?.text?.trim() || `CC BY 4.0 · ${sourceHost(url)}`;
      updateWaypoint(wp.id, { imageCredits: withCredit(wp.imageCredits, img, { url, text }) });
      setIsDirty(true);
      showToast(t`Found where this photo came from: ${sourceHost(url)}. Check its license on that page and edit the credit.`, "success");
      return;
    }
    showToast(t`This photo doesn't say where it came from. Drop it into Google Lens to search for it.`, "info");
    void invoke("open_in_explorer", { path: img }).catch(console.error);
    void invoke("plugin:opener|open_url", { url: "https://lens.google.com/" }).catch(console.error);
  };

  const removeImage = (idx: number) => {
    const images = [...wpImages];
    const pans = [...imagePans];
    const ai = [...imageAi];
    images.splice(idx, 1);
    pans.splice(idx, 1);
    ai.splice(idx, 1);
    updateWaypoint(wp.id, { images, imagePans: pans, imageAi: ai });
  };

  const moveImage = (from: number, to: number) => {
    if (from === to) return;
    const images = [...wpImages];
    const pans = wpImages.map((_, i) => imagePans[i] || "none");
    const ai = wpImages.map((_, i) => !!imageAi[i]);
    images.splice(to, 0, ...images.splice(from, 1));
    pans.splice(to, 0, ...pans.splice(from, 1));
    ai.splice(to, 0, ...ai.splice(from, 1));
    updateWaypoint(wp.id, { images, imagePans: pans, imageAi: ai });
  };

  const updateImagePan = (idx: number, pan: string) => {
    const pans = [...imagePans];
    pans[idx] = pan;
    updateWaypoint(wp.id, { imagePans: pans });
  };

  // Default off: with the setting off the person ticks only the few photos worth a ComfyUI clip.
  const updateImageAi = (idx: number, on: boolean) => {
    updateWaypoint(wp.id, { imageAi: wpImages.map((_, i) => (i === idx ? on : !!imageAi[i])) });
  };

  return { findingPhotos, handleImageSelect, findOnline, findSource, removeImage, moveImage, updateImagePan, updateImageAi };
}
