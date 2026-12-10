import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { convertFileSrc } from "@tauri-apps/api/core";
import { useState } from "react";
import { Folder, Loader2, Plus, Search, Sparkles, Trash2, Video } from "../../../../components/ui/icons";
import { openContextMenu, separator } from "../../../../components/ui/menuItems";
import { useWorkspace } from "../../../../hooks/useWorkspace";
import type { Waypoint } from "../../../../types";
import { creditLine, photoPans, shortCredit, sourceHost, videoCredit, withCredit } from "../../../../utils/photoCredits";
import { useCameraMotions } from "./useCameraMotions";
import { MAX_IMAGES, type usePhotoActions } from "./usePhotoActions";
import { call } from "../../../../services/backend";

export function PhotosTab({ wp, photos }: { wp: Waypoint; photos: ReturnType<typeof usePhotoActions> }) {
  const { updateWaypoint, setIsDirty, settings } = useWorkspace();
  const { findingPhotos, handleImageSelect, findOnline, findSource, removeImage, moveImage, updateImagePan, updateImageAi } = photos;
  const cameraMotions = useCameraMotions();
  const [dragImage, setDragImage] = useState<number | null>(null);
  const [dropImage, setDropImage] = useState<number | null>(null);

  const wpImages = wp.images || [];
  const imagePans = photoPans(wp);
  const imageAi = wp.imageAi || [];
  // "AI photo clips" on: every photo goes through ComfyUI anyway, so there is nothing to pick.
  const pickAiPerPhoto = (settings.photo_clip_engine ?? "ai") !== "ai";

  return (
                      <div>
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <p className="text-[11px] text-zinc-500">
                            <Trans>Add up to 3 images that will pop up during the narration at this stop</Trans>
                          </p>
                          <button
                            type="button"
                            onClick={() => void findOnline()}
                            disabled={findingPhotos || wpImages.length >= MAX_IMAGES}
                            title={t`Looks on Wikimedia Commons for free photos of this place. Sends the place name and position to Wikimedia.`}
                            className="shrink-0 inline-flex items-center gap-1.5 h-7 px-2.5 rounded-md border border-zinc-200 dark:border-white/10 text-[11px] font-medium text-zinc-700 dark:text-zinc-200 hover:bg-zinc-50 dark:hover:bg-white/5 disabled:opacity-40 disabled:pointer-events-none transition-colors"
                          >
                            {findingPhotos ? <Loader2 className="w-3 h-3 animate-spin" /> : <Search className="w-3 h-3" />}
                            {findingPhotos ? <Trans>Looking…</Trans> : <Trans>Find photos online</Trans>}
                          </button>
                        </div>
                        <div className="flex flex-wrap gap-3">
                          {wpImages.map((img, idx) => {
                            // A saved "panright" is the same move as the menu's "pan-right".
                            const currentPan = imagePans[idx].replace(/^pan(?=[a-z])/, "pan-");
                            return (
                              <div
                                key={`${img}-${idx}`}
                                onContextMenu={(e) =>
                                  openContextMenu(e, [
                                    { type: "label", label: img.split(/\\|\//).pop() || img },
                                    {
                                      label: t`Camera Angle`,
                                      icon: Video,
                                      submenu: [
                                        {
                                          label: t`None`,
                                          checked: currentPan === "none",
                                          onSelect: () => updateImagePan(idx, "none"),
                                        },
                                        separator,
                                        ...cameraMotions.map(({ value, label: motionLabel, icon }) => ({
                                          label: motionLabel,
                                          icon,
                                          checked: currentPan === value,
                                          onSelect: () => updateImagePan(idx, value),
                                        })),
                                      ],
                                    },
                                    pickAiPerPhoto && currentPan !== "none" && !currentPan.startsWith("addon:") && {
                                      label: t`AI clip for this photo`,
                                      icon: Sparkles,
                                      checked: !!imageAi[idx],
                                      onSelect: () => updateImageAi(idx, !imageAi[idx]),
                                    },
                                    {
                                      label: t`Reveal in File Explorer`,
                                      icon: Folder,
                                      onSelect: () =>
                                        void call("open_in_explorer", { path: img }).catch(console.error),
                                    },
                                    separator,
                                    {
                                      label: t`Remove Image`,
                                      icon: Trash2,
                                      danger: true,
                                      onSelect: () => removeImage(idx),
                                    },
                                  ])
                                }
                                draggable
                                onDragStart={() => setDragImage(idx)}
                                onDragEnd={() => {
                                  setDragImage(null);
                                  setDropImage(null);
                                }}
                                onDragOver={(e) => {
                                  if (dragImage === null) return;
                                  e.preventDefault();
                                  setDropImage(idx);
                                }}
                                onDrop={(e) => {
                                  e.preventDefault();
                                  if (dragImage !== null) moveImage(dragImage, idx);
                                  setDragImage(null);
                                  setDropImage(null);
                                }}
                                className={`group w-48 rounded-lg border overflow-hidden bg-white dark:bg-zinc-950 cursor-grab active:cursor-grabbing ${
                                  dropImage === idx && dragImage !== idx
                                    ? "border-navi ring-2 ring-navi/30"
                                    : "border-zinc-200 dark:border-white/10"
                                } ${dragImage === idx ? "opacity-50" : ""}`}
                              >
                                <div className="relative aspect-4/3 bg-zinc-100 dark:bg-zinc-800">
                                  <img
                                    draggable={false}
                                    src={convertFileSrc(img)}
                                    alt={t`Waypoint ${idx}`}
                                    className="w-full h-full object-cover"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => removeImage(idx)}
                                    title={t`Remove Image`}
                                    aria-label={t`Remove Image`}
                                    className="absolute top-1.5 right-1.5 p-1 rounded-md bg-black/55 text-white opacity-0 group-hover:opacity-100 focus:opacity-100 hover:bg-red-500 transition"
                                  >
                                    <Trash2 className="w-3 h-3" />
                                  </button>
                                </div>
                                <div className="p-2 space-y-1.5">
                                  <p className="text-[11px] text-zinc-600 dark:text-zinc-400 truncate" title={img}>
                                    {img.split(/\\|\//).pop()}
                                  </p>
                                  <div className="flex items-center gap-1">
                                    <input
                                      value={wp.imageCredits?.[img]?.text ?? ""}
                                      onChange={(e) => {
                                        updateWaypoint(wp.id, { imageCredits: withCredit(wp.imageCredits, img, { text: e.target.value }) });
                                        setIsDirty(true);
                                      }}
                                      placeholder={(wp.imageCredits?.[img] && shortCredit(wp.imageCredits[img])) || t`Photo credit`}
                                      title={t`Shown in the video while this photo is on screen`}
                                      aria-label={t`Photo credit`}
                                      className="flex-1 min-w-0 h-6 px-1.5 rounded-md border border-zinc-200 dark:border-white/10 bg-transparent text-[11px] text-zinc-800 dark:text-zinc-200 placeholder:text-zinc-400 focus:outline-none focus:ring-1 focus:ring-navi/40"
                                    />
                                    <div className="flex shrink-0 rounded-md border border-zinc-200 dark:border-white/10 overflow-hidden" role="radiogroup" aria-label={t`Credit corner`}>
                                      {(["left", "right"] as const).map((corner) => {
                                        const on = (wp.imageCredits?.[img]?.corner ?? "right") === corner;
                                        return (
                                          <button
                                            key={corner}
                                            type="button"
                                            role="radio"
                                            aria-checked={on}
                                            disabled={!videoCredit(wp.imageCredits?.[img])}
                                            onClick={() => {
                                              updateWaypoint(wp.id, { imageCredits: withCredit(wp.imageCredits, img, { corner }) });
                                              setIsDirty(true);
                                            }}
                                            title={corner === "left" ? t`Credit bottom left` : t`Credit bottom right`}
                                            aria-label={corner === "left" ? t`Credit bottom left` : t`Credit bottom right`}
                                            className={`w-6 h-6 flex items-center justify-center transition-colors disabled:opacity-40 ${
                                              on ? "bg-navi/10 text-navi" : "text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200"
                                            }`}
                                          >
                                            <span className={`block w-2.5 h-2.5 border-b-2 ${corner === "left" ? "border-l-2" : "border-r-2"} border-current`} />
                                          </button>
                                        );
                                      })}
                                    </div>
                                  </div>
                                  {wp.imageCredits?.[img]?.url ? (
                                    <button
                                      type="button"
                                      onClick={() => void call("plugin:opener|open_url", { url: wp.imageCredits![img].url }).catch(console.error)}
                                      title={`${creditLine(wp.imageCredits[img]) || wp.imageCredits[img].url}
    ${t`Open the page this photo came from`}`}
                                      className="block w-full text-left text-[10px] text-zinc-400 hover:text-navi truncate transition-colors"
                                    >
                                      {shortCredit(wp.imageCredits[img]) || sourceHost(wp.imageCredits[img].url)}
                                    </button>
                                  ) : (
                                    <button
                                      type="button"
                                      onClick={() => void findSource(img)}
                                      title={t`Look up where this photo was downloaded from and keep the link`}
                                      className="flex items-center gap-1 text-[10px] text-zinc-400 hover:text-navi transition-colors"
                                    >
                                      <Search className="w-3 h-3" />
                                      <Trans>Find source</Trans>
                                    </button>
                                  )}
                                  <div>
                                    <p className="text-[10px] text-zinc-400 mb-1">
                                      <Trans>Camera Angle</Trans>
                                    </p>
                                    <div className="flex items-center gap-0.5" role="radiogroup">
                                      {cameraMotions.map(({ value, label: motionLabel, icon: Icon }) => {
                                        const selected = currentPan === value;
                                        return (
                                          <button
                                            key={value}
                                            type="button"
                                            role="radio"
                                            aria-checked={selected}
                                            onClick={() => updateImagePan(idx, selected ? "none" : value)}
                                            title={motionLabel}
                                            aria-label={motionLabel}
                                            className={`flex-1 h-6 flex items-center justify-center rounded transition-colors ${
                                              selected
                                                ? "bg-navi text-white"
                                                : "text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800 dark:hover:bg-white/5 dark:hover:text-zinc-200"
                                            }`}
                                          >
                                            <Icon className="w-3 h-3" />
                                          </button>
                                        );
                                      })}
                                    </div>
                                  </div>
                                </div>
                              </div>
                            );
                          })}

                          {wpImages.length < MAX_IMAGES && (
                            <button
                              type="button"
                              onClick={handleImageSelect}
                              className="w-48 aspect-4/3 rounded-lg border border-dashed border-zinc-300 dark:border-white/15 flex flex-col items-center justify-center gap-1.5 text-zinc-500 hover:text-zinc-800 hover:border-zinc-400 hover:bg-zinc-50 dark:hover:text-zinc-200 dark:hover:border-white/25 dark:hover:bg-white/2 transition-colors"
                            >
                              <span className="w-8 h-8 rounded-full bg-zinc-100 dark:bg-white/5 flex items-center justify-center">
                                <Plus className="w-4 h-4" />
                              </span>
                              <span className="text-[12px] font-medium">
                                <Trans>Add photo</Trans>
                              </span>
                            </button>
                          )}
                        </div>
                      </div>
  );
}
