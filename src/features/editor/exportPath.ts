import { forbiddenInName } from "../../services/placePhotos";

export const exportFileName = (projectName: string) =>
  `${projectName.replace(forbiddenInName, " ").replace(/\s+/g, " ").trim() || "video"}.mp4`;

export const withMp4 = (path: string) => (/\.mp4$/i.test(path) ? path : `${path}.mp4`);
