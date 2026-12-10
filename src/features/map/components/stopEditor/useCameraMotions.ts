import { t } from "@lingui/core/macro";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Footprints, Sparkles, Undo2, ZoomIn, ZoomOut } from "../../../../components/ui/icons";
import { useAddons } from "../../../../hooks/useAddons";

// The editor's built-in moves, then every enabled photo-effect add-on as "addon:<id>" (the preset the Python side reads).
// Built-in effects are the moves already listed, saved under their plain names, so they are left out.
export function useCameraMotions() {
  // wan and ltx are add-ons too, but they make the moves listed below, not extra ones
  const effects = useAddons("clip-effect").filter((a) => !a.builtin && a.id !== "wan" && a.id !== "ltx");
  return [
    { value: "pan-left", label: t`Pan Left`, icon: ArrowLeft },
    { value: "pan-right", label: t`Pan Right`, icon: ArrowRight },
    { value: "pan-up", label: t`Pan Up`, icon: ArrowUp },
    { value: "pan-down", label: t`Pan Down`, icon: ArrowDown },
    { value: "zoom-in", label: t`Dolly In`, icon: ZoomIn },
    { value: "zoom-out", label: t`Dolly Out`, icon: ZoomOut },
    { value: "walk-in", label: t`Walk In`, icon: Footprints },
    { value: "walk-back", label: t`Walk Back`, icon: Undo2 },
    ...effects.map((a) => ({ value: `addon:${a.id}`, label: a.name, icon: Sparkles })),
  ];
}
