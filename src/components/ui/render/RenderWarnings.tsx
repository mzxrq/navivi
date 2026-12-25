import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import type { RenderWarning } from "../../../utils/pipelineLog";

function message({ code, detail, detail: error }: RenderWarning) {
  if (code === "music" && !detail) return t`The music could not be added. The video has no music.`;
  if (code === "logo") return t`The logo could not be added. The video has no logo.`;
  if (code === "subtitles") return t`Subtitles and titles could not be burned into the video.`;
  if (code === "noise") return t`The noise could not be reduced: ${error}`;
  if (code === "overlay") return t`A banner, image or video could not be read and was left out: ${detail}`;
  if (code === "sound" || code === "music") return detail ? t`An audio clip is missing and was left out: ${detail}` : t`The audio clips could not be added to the video.`;
  const name = detail === "overview" ? t`Route overview` : detail === "finale" ? t`Finale` : detail;
  return name ? t`A voice clip is missing, so that part is silent: ${name}` : t`Some narration is missing, so parts of the video are silent.`;
}

/** What was left out of a video that was still made. */
export function RenderWarnings({ warnings }: { warnings: RenderWarning[] }) {
  if (!warnings.length) return null;
  return (
    <div role="alert" className="w-full max-w-md rounded-lg border border-amber-200 dark:border-amber-900/40 bg-amber-50 dark:bg-amber-950/20 p-3 text-left text-[12px] text-amber-800 dark:text-amber-300">
      <p className="font-semibold">
        <Trans>Finished with warnings</Trans>
      </p>
      <ul className="mt-1 space-y-0.5 max-h-24 overflow-y-auto custom-scrollbar select-text">
        {warnings.map((w) => (
          <li key={`${w.code}:${w.detail}`}>{message(w)}</li>
        ))}
      </ul>
    </div>
  );
}
