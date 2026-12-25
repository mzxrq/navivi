import { t } from "@lingui/core/macro";
import { useMemo } from "react";
import { useWorkspace } from "../../hooks/useWorkspace";
import { clipTitle } from "./clipNames";
import type { Segment } from "./model";

/** What a clip is called on screen: its stop, or the part of the video it is. */
export function useClipTitle() {
  const { waypoints } = useWorkspace();
  const stopNames = useMemo(() => waypoints.map((w) => w.name), [waypoints]);
  const words = { walkTo: (name: string) => t`Walk to ${name}`, overview: t`Course overview`, intro: t`Intro`, outro: t`Ending`, finale: t`Finale` };
  return (seg: Pick<Segment, "label" | "video">) => clipTitle(seg, stopNames, words);
}
