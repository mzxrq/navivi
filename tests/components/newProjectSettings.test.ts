import { describe, expect, it } from "vitest";
import { DEFAULT_CHOICES, newProjectSettings, type NewProjectChoices } from "../../src/components/ui/newProjectSettings";
import { FACTORY_LOOK } from "../../src/features/editor/cardLook";
import { stripApiKeys } from "../../src/utils/apiKeys";

const pick = (o: Partial<NewProjectChoices>): NewProjectChoices => ({ ...DEFAULT_CHOICES, cards: FACTORY_LOOK, ...o });

describe("newProjectSettings", () => {
  it("classic writes no hud and no theme, and removes a default hud when merged like updateSettings", () => {
    const s = newProjectSettings(pick({ look: "classic" }));
    expect("hud" in s && s.hud === undefined).toBe(true);
    expect("theme" in s).toBe(false);
    const merged = { ...({ hud: { theme: "light" }, theme: "light" } as object), ...stripApiKeys(s) } as Record<string, unknown>;
    expect(merged.hud).toBeUndefined();
  });

  it("dark and light write a themed hud and the theme", () => {
    expect(newProjectSettings(pick({ look: "dark" }))).toMatchObject({ hud: { theme: "light", cards: FACTORY_LOOK }, theme: "dark" });
    expect(newProjectSettings(pick({ look: "light" }))).toMatchObject({ hud: { theme: "light", cards: FACTORY_LOOK }, theme: "light" });
  });

  it("maps travel", () => {
    expect(newProjectSettings(pick({ travel: "driving" }))).toMatchObject({ default_route_mode: "driving", route_mode_per_stop: false });
    expect(newProjectSettings(pick({ travel: "walking" }))).toMatchObject({ default_route_mode: "walking", route_mode_per_stop: false });
    expect(newProjectSettings(pick({ travel: "per_stop" }))).toMatchObject({ default_route_mode: "walking", route_mode_per_stop: true });
  });

  it("passes overview, opening and narration through", () => {
    expect(newProjectSettings(pick({ overview: "map", opening: "documentary", narration: "ja" }))).toMatchObject({
      overview_style: "map",
      intro_style: "documentary",
      narration_language: "ja",
    });
  });
});
