// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { VideoLookSettings } from "../../src/components/ui/settings/VideoLookSettings";

const onChange = vi.fn();
const show = (options: object) => render(<I18nProvider i18n={i18n}><VideoLookSettings options={options} show={["outro"]} onChange={onChange} /></I18nProvider>);
const choice = (name: string) => screen.getByRole("button", { name });

beforeEach(() => (i18n.loadAndActivate({ locale: "en", messages: {} }), onChange.mockReset()));
afterEach(cleanup);

it("starts from the last walk's map until the photo is chosen", () => {
  show({});
  expect(choice("Last walk's map").getAttribute("aria-pressed")).toBe("true");
  expect(onChange).not.toHaveBeenCalled();
  fireEvent.click(choice("Last stop's photo"));
  expect(onChange).toHaveBeenCalledWith({ finale_shrink_without_voice: true });
});

it("leaves no trace when the map is chosen back", () => {
  show({ finale_shrink_without_voice: true });
  expect(choice("Last stop's photo").getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(choice("Last walk's map"));
  expect(onChange).toHaveBeenCalledWith({ finale_shrink_without_voice: undefined });
});

it("is not offered without that ending", () => {
  show({ enable_finale: false });
  expect(screen.queryByText("Ending starts from")).toBeNull();
});
