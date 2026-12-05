import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { dialogInput } from "../../../../components/ui/Dialog";
import { type CueTag, ScriptInput } from "../../../../components/ui/ScriptInput";
import { useWorkspace } from "../../../../hooks/useWorkspace";
import type { Waypoint } from "../../../../types";
import { inSubCourse } from "../../../../utils/courses";
import { usesScrollOutro } from "../../../../utils/videoLook";
import type { useStopScripts } from "./useStopScripts";

export function legCues(streetViews: boolean, turnPhotos: boolean): CueTag[] {
  return [
    "start", "arrive", "end", "slow", "fast", "stop", "walk on 6", "at 1", "at 50%",
    ...(streetViews ? (["view", "view wait", "view wait slow", "/view"] as CueTag[]) : []),
    ...(turnPhotos ? (["turn", "turn wait", "/turn"] as CueTag[]) : []),
  ];
}

interface ScriptsTabProps {
  wp: Waypoint;
  isClosed: boolean;
  isDest: boolean;
  isStreetView: boolean;
  visited: boolean;
  routeDirections: boolean;
  scripts: ReturnType<typeof useStopScripts>;
}

export function ScriptsTab({ wp, isClosed, isDest, isStreetView, visited, routeDirections, scripts }: ScriptsTabProps) {
  const { waypoints, updateWaypoint, settings, updateSettings } = useWorkspace();
  const { thoughtProcess, handleGenerateScript, cancelGeneration } = scripts;

  const scriptSections = isClosed
    ? [
        {
          type: "attraction" as const,
          title: t`Why it's closed`,
          description: t`Why this place can't be visited. Read in the overview after the stop-bys, and in its photo clip before the leg that passes it.`,
          value: wp.attractionNarration || "",
          onChange: (v: string) => updateWaypoint(wp.id, { attractionNarration: v }),
        },
      ]
    : [
    {
      type: "arriving" as const,
      title: t`Arriving Script`,
      description: t`Spoken while the route travels to this stop.`,
      value: wp.arrivingNarration || "",
      onChange: (v: string) => updateWaypoint(wp.id, { arrivingNarration: v }),
    },
    ...(!visited
      ? []
      : [
          {
            type: "attraction" as const,
            title: t`Attraction Script`,
            description: t`Spoken over this stop's photos once you arrive.`,
            value: wp.attractionNarration || "",
            onChange: (v: string) => updateWaypoint(wp.id, { attractionNarration: v }),
          },
        ]),
  ];

  return (
    <div className="space-y-5 max-w-2xl">
      {scriptSections.map((section) => (
        <section key={section.type}>
          <h3 className="text-[12px] font-semibold text-zinc-800 dark:text-zinc-200">
            {section.title}
          </h3>
          <p className="text-[11px] text-zinc-500 mb-1">{section.description}</p>
          <ScriptInput
            showLabel={false}
            thoughtProcess={thoughtProcess}
            value={section.value}
            onChange={section.onChange}
            isGenerating={wp.generatingScriptType === section.type}
            onCancel={cancelGeneration}
            onGenerate={(prompt) => handleGenerateScript(section.type, prompt)}
            aiEnabled={!!settings.ai_features_enabled || (routeDirections && section.type === "arriving")}
            promptOptional={routeDirections && section.type === "arriving"}
            // Over the photos, a {next} picks when the next one comes in; the walk's cues mean nothing there.
            cues={section.type === "attraction" ? ((wp.images?.length ?? 0) > 1 ? ["next"] : []) : legCues(waypoints.some((w) => w.isStreetView), !!settings.street_photos_at_turns)}
          />
        </section>
      ))}
      {isDest && settings.enable_finale !== false && settings.enable_outro !== false && (
        <section>
          <h3 className="text-[12px] font-semibold text-zinc-800 dark:text-zinc-200">
            <Trans>Ending narration</Trans>
          </h3>
          <p className="text-[11px] text-zinc-500 mb-1">
            <Trans>Spoken while the camera pulls back from this last stop to the whole route, before the outro.</Trans>
          </p>
          <ScriptInput
            showLabel={false}
            value={settings.finale_narration ?? ""}
            onChange={(v) => updateSettings({ finale_narration: v || undefined })}
            isGenerating={false}
            onGenerate={() => {}}
            cues={[]}
          />
        </section>
      )}
      {!isStreetView && !inSubCourse(wp) && usesScrollOutro(settings) && (
        <section>
          <h3 className="text-[12px] font-semibold text-zinc-800 dark:text-zinc-200">
            <Trans>Outro description</Trans>
          </h3>
          <p className="text-[11px] text-zinc-500 mb-1">
            <Trans>Shown under this place's photo in the themed outro. The box grows with the text, up to about 7 lines.</Trans>
          </p>
          <textarea
            rows={3}
            aria-label={t`Outro description`}
            value={wp.outroDescription ?? ""}
            onChange={(e) => updateWaypoint(wp.id, { outroDescription: e.target.value })}
            className={`${dialogInput.replace("h-9 ", "")} py-2 leading-relaxed resize-y`}
          />
        </section>
      )}
    </div>
  );
}
