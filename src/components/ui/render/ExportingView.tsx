import { Trans } from "@lingui/react/macro";
import { Loader2 } from "../icons";
import type { RenderSession } from "../../../hooks/useRenderSession";

/** Step 3: stitching. */
export function ExportingView({ session }: { session: RenderSession }) {
  return (
    <div className="flex-1 flex flex-col items-center justify-center text-center animate-in fade-in duration-500 py-10 short:py-5 px-5 sm:px-6">
      <Loader2 className="w-14 h-14 short:w-10 short:h-10 text-navi animate-spin mb-6 short:mb-3 mx-auto" />
      <h3 className="text-2xl font-bold text-zinc-900 dark:text-zinc-100 mb-2">
        <Trans>Stitching Videos & Finalizing Export...</Trans>
      </h3>
      <p className="text-sm text-zinc-500 max-w-md">
        <Trans>
          Combining all route segments, narration voiceovers, and
          transitions into your completed master navigation video.
        </Trans>
      </p>
    </div>
  );
}
