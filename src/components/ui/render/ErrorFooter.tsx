import { Trans } from "@lingui/react/macro";
import type { RenderSession } from "../../../hooks/useRenderSession";
import { call } from "../../../services/backend";

/** Close or retry after a failed run. */
export function ErrorFooter({ session }: { session: RenderSession }) {
  const {
    restart, setIsRendering,
} = session;

  return (
    <div className="px-5 sm:px-6 py-3 bg-zinc-50 dark:bg-zinc-950 border-t border-zinc-100 dark:border-zinc-800 flex justify-end shrink-0 gap-3">
      <button
        onClick={() => setIsRendering(false)}
        className="px-5 py-2.5 text-zinc-600 dark:text-zinc-300 text-sm font-medium rounded-lg hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors"
      >
        <Trans>Close</Trans>
      </button>
      <button
        onClick={async () => {
          try {
            await call("cancel_render");
          } catch {
            // No live child after failure
          }
                    restart();
        }}
        className="px-5 py-2.5 bg-zinc-800 text-zinc-200 text-sm font-semibold rounded-lg hover:bg-zinc-700 transition-colors"
      >
        <Trans>Retry</Trans>
      </button>
    </div>
  );
}
