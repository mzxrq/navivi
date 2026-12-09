// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../../../src/components/view/ProjectSettingsModal", () => ({
  OpenProjectSettings: ({ group }: { group: string }) => <p>group:{group}</p>,
}));

import { ProjectTab } from "../../../src/components/ui/settings/ProjectTab";

i18n.load("en", {});
i18n.activate("en");
afterEach(cleanup);

describe("ProjectTab", () => {
  it("starts on Video and shows one group at a time", () => {
    render(<I18nProvider i18n={i18n}><ProjectTab /></I18nProvider>);
    expect(screen.getByText("group:video")).toBeTruthy();
    for (const [name, id] of [["Route and map", "route"], ["Pace and camera", "pace"], ["Photos and cards", "photos"], ["Overview and outro", "overview"], ["Voice and subtitles", "voice"], ["Page layout", "layout"]]) {
      fireEvent.click(screen.getByRole("tab", { name }));
      expect(screen.getByText(`group:${id}`)).toBeTruthy();
    }
  });
});
