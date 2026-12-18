import { convertFileSrc } from "@tauri-apps/api/core";
import type { RecentProjects } from "../../../types";
import { Map } from "../../ui/icons";

export function ProjectThumb({ project, className = "" }: { project: RecentProjects; className?: string }) {
  return (
    <div className={`relative flex aspect-video items-center justify-center overflow-hidden bg-raised ${className}`}>
      {project.thumbnailPath ? (
        <img src={`${convertFileSrc(project.thumbnailPath)}?v=${project.lastOpened}`} alt="" className="absolute inset-0 size-full object-cover" />
      ) : (
        <Map className="size-7 text-zinc-400 dark:text-zinc-600" />
      )}
    </div>
  );
}
