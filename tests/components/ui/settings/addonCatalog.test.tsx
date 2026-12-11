// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import { I18nProvider } from "@lingui/react";
import { i18n } from "@lingui/core";
import { describe, expect, it, vi } from "vitest";
import { AddonCatalog } from "../../../../src/components/ui/settings/AddonCatalog";

const entry = (name: string, kind: string) => ({ id: name, name, description: "", version: "1.0.0", kind, runsCode: false, state: "install" });
vi.mock("../../../../src/services/sidecar", () => ({
  callSidecar: () => Promise.resolve({ success: true, addons: [entry("Kada", "theme"), entry("Qwen", "voice"), entry("Wan", "clip-effect")] }),
}));

describe("marketplace filter", () => {
  it("shows one kind of add-on at a time", async () => {
    i18n.loadAndActivate({ locale: "en", messages: {} });
    render(<I18nProvider i18n={i18n}><AddonCatalog installed={[]} busy={false} error="" onInstall={() => {}} /></I18nProvider>);
    await screen.findByText("Kada 1.0.0");
    fireEvent.click(screen.getByRole("button", { name: "Voices" }));
    expect(screen.queryByText("Kada 1.0.0")).toBeNull();
    expect(screen.getByText("Qwen 1.0.0")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Other" }));
    expect(screen.getByText("Wan 1.0.0")).toBeTruthy();
    expect(screen.queryByText("Qwen 1.0.0")).toBeNull();
  });
});
