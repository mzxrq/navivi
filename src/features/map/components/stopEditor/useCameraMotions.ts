import { t } from "@lingui/core/macro";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Footprints, Undo2, ZoomIn, ZoomOut } from "../../../../components/ui/icons";

export function useCameraMotions() {
  return [
    { value: "pan-left", label: t`Pan Left`, icon: ArrowLeft },
    { value: "pan-right", label: t`Pan Right`, icon: ArrowRight },
    { value: "pan-up", label: t`Pan Up`, icon: ArrowUp },
    { value: "pan-down", label: t`Pan Down`, icon: ArrowDown },
    { value: "zoom-in", label: t`Dolly In`, icon: ZoomIn },
    { value: "zoom-out", label: t`Dolly Out`, icon: ZoomOut },
    { value: "walk-in", label: t`Walk In`, icon: Footprints },
    { value: "walk-back", label: t`Walk Back`, icon: Undo2 },
  ];
}
