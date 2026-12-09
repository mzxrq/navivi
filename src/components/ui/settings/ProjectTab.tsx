import { useState } from "react";
import { t } from "@lingui/core/macro";
import { OpenProjectSettings, type ProjectGroup } from "../../view/ProjectSettingsModal";

/** The open project's settings in seven groups (they were spread over the Project, Video and Voice tabs). */
export function ProjectTab() {
  const [group, setGroup] = useState<ProjectGroup>("video");
  const groups: { id: ProjectGroup; label: string }[] = [
    { id: "video", label: t`Video` },
    { id: "route", label: t`Route and map` },
    { id: "pace", label: t`Pace and camera` },
    { id: "photos", label: t`Photos and cards` },
    { id: "overview", label: t`Overview and outro` },
    { id: "voice", label: t`Voice and subtitles` },
    { id: "layout", label: t`Page layout` },
  ];
  return (
    <div className="space-y-5">
      <div role="tablist" aria-label={t`Project settings groups`} className="flex flex-wrap gap-0.5">
        {groups.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={group === id}
            onClick={() => setGroup(id)}
            className={`h-7 px-2 rounded-md text-[12px] transition-colors ${
              group === id
                ? "bg-navi/10 text-navi font-medium"
                : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-white/5 hover:text-zinc-900 dark:hover:text-zinc-100"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div key={group} className="space-y-6"><OpenProjectSettings group={group} /></div>
    </div>
  );
}
