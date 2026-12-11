// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const workspace = vi.hoisted(() => ({ value: {} as Record<string, unknown> }));
vi.mock("../../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => workspace.value }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(), convertFileSrc: (p: string) => p }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn() }));

import { LogoSettings } from "../../../../src/components/ui/settings/LogoSettings";

i18n.load("en", {});
i18n.activate("en");
afterEach(cleanup);

const show = (settings: object, directory_path: string) => {
  workspace.value = { settings, metadata: { directory_path }, updateSettings: vi.fn(), setIsDirty: vi.fn() };
  render(<I18nProvider i18n={i18n}><LogoSettings /></I18nProvider>);
};

describe("LogoSettings", () => {
  it("names the preview, the remove button and the corner choice", () => {
    show({ logo: { file: "assets/image/mark.png", corner: "top-right", size: 8 } }, "C:/p");
    expect(screen.getByRole("img", { name: "mark.png" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove logo" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "Corner" })).toBeTruthy();
  });

  it("says in plain text why a file cannot be chosen yet", () => {
    show({}, "");
    expect(screen.getByText("Save the project first.")).toBeTruthy();
  });
});
