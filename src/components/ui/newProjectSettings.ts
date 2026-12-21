import type { ProjectSettings } from "../../types";

// What a new project starts with besides the form's answers; an older project without photo_board keeps the center plate.
export const newProjectSettings: Partial<ProjectSettings> = {
  photo_board: { layers: { powered_by: { place: "footer" } } },
};
