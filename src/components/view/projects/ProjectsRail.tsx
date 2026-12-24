import { useLingui } from "@lingui/react";
import { t } from "@lingui/core/macro";
import { ACCENTS, accentLabel } from "../../../config/accents";
import { useTheme } from "../../../hooks/useTheme";
import { LayoutGrid, Settings } from "../../ui/icons";
import { Tip } from "../../ui/Tip";
import { focusRing } from "../../ui/frame";

const railButton = `group/tool relative flex size-10 items-center justify-center rounded-xl text-zinc-600 transition hover:bg-raised dark:text-zinc-400 ${focusRing}`;

export function ProjectsRail({ onAbout, onSettings }: { onAbout: () => void; onSettings: () => void }) {
  const { i18n } = useLingui();
  const { accentTheme, setAccentTheme } = useTheme();
  const about = t`About Navivi`;
  const settings = t`Settings`;
  return (
    <nav aria-label={t`Projects`} className="row-span-2 flex flex-col items-center gap-2 rounded-[20px] bg-panel py-3">
      <button type="button" onClick={onAbout} aria-label={about} className={`group/tool relative mb-2 flex size-10 items-center justify-center rounded-full bg-raised transition hover:brightness-95 dark:hover:brightness-125 ${focusRing}`}>
        <img src="/navivi.svg" alt="" className="size-6" />
        <Tip label={about} align="start" />
      </button>
      <span aria-current="page" className="flex size-10 items-center justify-center rounded-xl bg-raised text-zinc-900 dark:text-zinc-100" title={t`Projects`}>
        <LayoutGrid className="size-[18px]" />
      </span>
      <div className="flex-1" />
      <div role="group" aria-label={t`Accent color`} className="flex flex-col items-center">
        {ACCENTS.map((accent) => {
          const label = accentLabel(i18n, accent.id);
          const selected = accentTheme === accent.id;
          return (
            <button key={accent.id} type="button" aria-label={label} aria-pressed={selected} onClick={() => setAccentTheme(accent.id)} className={`group/tool relative flex h-8 w-10 items-center justify-center rounded-lg ${focusRing}`}>
              <span style={{ backgroundColor: accent.color }} className={`size-3.5 rounded-full outline-offset-2 transition ${selected ? "outline-2 outline-zinc-900 dark:outline-white" : "group-hover/tool:scale-125"}`} />
              <Tip label={label} align="start" />
            </button>
          );
        })}
      </div>
      <button type="button" onClick={onSettings} aria-label={settings} className={`${railButton} mt-2`}>
        <Settings className="size-[18px]" />
        <Tip label={settings} align="start" />
      </button>
    </nav>
  );
}
