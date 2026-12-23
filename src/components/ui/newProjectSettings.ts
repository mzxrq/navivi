import type { CardLook } from "../../features/editor/cardLook";
import type { ProjectSettings } from "../../types";

export type NewProjectChoices = {
  travel: "walking" | "driving" | "per_stop";
  look: "classic" | "dark" | "light";
  cards: CardLook;
  overview: "walk" | "course" | "map";
  opening: "slideshow" | "cinematic" | "documentary";
  narration: "auto" | "ja" | "en";
};

export const DEFAULT_CHOICES: Omit<NewProjectChoices, "cards"> = {
  travel: "walking",
  look: "light",
  overview: "walk",
  opening: "slideshow",
  narration: "auto",
};

export function newProjectSettings(c: NewProjectChoices): Partial<ProjectSettings> {
  const themed = c.look !== "classic";
  return {
    default_route_mode: c.travel === "per_stop" ? "walking" : c.travel,
    route_mode_per_stop: c.travel === "per_stop",
    // Explicit undefined so a spread over the defaults drops any hud.
    hud: themed ? { theme: "light", cards: c.cards } : undefined,
    ...(themed ? { theme: c.look as "dark" | "light" } : {}),
    overview_style: c.overview,
    intro_style: c.opening,
    narration_language: c.narration,
    // An older project without photo_board keeps the center plate.
    photo_board: { layers: { powered_by: { place: "footer" } } },
  };
}
