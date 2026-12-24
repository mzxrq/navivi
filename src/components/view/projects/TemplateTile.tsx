import { Trans } from "@lingui/react/macro";
import { Map } from "../../ui/icons";
import { focusRing } from "../../ui/frame";

export function TemplateTile({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={`flex min-h-16 w-full items-center gap-3 rounded-xl bg-tile p-3 text-left transition hover:brightness-95 dark:hover:brightness-125 ${focusRing}`}>
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-navi/15 text-navi-900 dark:text-navi">
        <Map className="size-5" />
      </span>
      <span className="min-w-0">
        <span className="block truncate text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          <Trans>Kyoto Demo Route</Trans>
        </span>
        <span className="block truncate text-xs text-zinc-600 dark:text-zinc-400">
          <Trans>Pre-configured sample project</Trans>
        </span>
      </span>
    </button>
  );
}
