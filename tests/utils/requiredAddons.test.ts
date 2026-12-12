import { describe, expect, it } from "vitest";
import { missingAddonIds, requiredAddonIds } from "../../src/utils/requiredAddons";

describe("requiredAddonIds", () => {
  it("collects the theme, a non-built-in voice engine and photo-move add-ons once", () => {
    const ids = requiredAddonIds(
      { hud: { theme: "sea" }, tts: { engine: "irodori" } },
      [{ imagePans: ["pan-left", "addon:slow-zoom"] }, { imagePans: ["addon:slow-zoom"] }],
    );
    expect(ids.sort()).toEqual(["irodori", "sea", "slow-zoom"]);
  });
  it("names the online AI add-on when a project picked an online provider", () => {
    expect(requiredAddonIds({ ai_provider: "openai" }, [])).toEqual(["online-ai"]);
    expect(requiredAddonIds({ ai_provider: "ollama" }, [])).toEqual([]);
  });
  it("names nothing for a classic project", () => {
    expect(requiredAddonIds({ tts: { engine: "kokoro" } }, [{}])).toEqual([]);
    expect(requiredAddonIds(undefined, [])).toEqual([]);
  });
});

describe("missingAddonIds", () => {
  it("lists ids that are absent or switched off", () => {
    const installed = [{ id: "sea", enabled: true }, { id: "irodori", enabled: false }];
    expect(missingAddonIds(["sea", "irodori", "mine"], installed)).toEqual(["irodori", "mine"]);
  });
});
