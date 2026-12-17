import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { AssistantChat } from "../../../features/assistant/AssistantChat";
import { focusRing, panel } from "./styles";
import { PanelHeader } from "./PanelHeader";
import { TemplateTile } from "./TemplateTile";

type Props = {
  aiReady: boolean | null;
  onDraw: () => void;
  onGpsFile: () => void;
  onBrochure: () => void;
  onDemo: () => void;
};

export function NewVideoPanel({ aiReady, onDraw, onGpsFile, onBrochure, onDemo }: Props) {
  const tiles = [
    { name: t`Draw on a map`, hint: t`Add stops yourself`, onClick: onDraw, off: false },
    { name: t`GPS file`, hint: t`GPX, FIT, TCX or KML`, onClick: onGpsFile, off: false },
    { name: t`Brochure`, hint: aiReady ? t`PDF or Word` : t`Needs AI (Settings)`, onClick: onBrochure, off: !aiReady },
  ];
  return (
    <section aria-label={t`New video`} className={`${panel} overflow-y-auto custom-scrollbar`}>
      <PanelHeader>
        <Trans>New video</Trans>
      </PanelHeader>
      {aiReady && (
        <div className="shrink-0">
          <AssistantChat variant="hero" />
        </div>
      )}
      <div className="grid shrink-0 grid-cols-2 gap-2">
        {tiles.map((tile, i) => (
          <button
            key={tile.name}
            type="button"
            onClick={tile.onClick}
            className={`flex min-h-16 min-w-0 flex-col justify-center gap-1 py-2 rounded-xl bg-tile px-3 text-left transition hover:brightness-95 dark:hover:brightness-125 ${i === 2 ? "col-span-2" : ""} ${focusRing}`}
          >
            <span className={`line-clamp-2 text-sm font-semibold leading-[18px] ${tile.off ? "text-zinc-500" : "text-navi-900 dark:text-navi"}`}>{tile.name}</span>
            <span className="line-clamp-2 text-xs leading-4 text-zinc-600 dark:text-zinc-400">{tile.hint}</span>
          </button>
        ))}
      </div>
      <h3 className="mt-1 flex h-6 shrink-0 items-center text-sm font-semibold text-zinc-700 dark:text-zinc-300">
        <Trans>Templates</Trans>
      </h3>
      <div className="shrink-0">
        <TemplateTile onClick={onDemo} />
      </div>
    </section>
  );
}
