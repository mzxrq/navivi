// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ItemStyleControls } from "../../../src/features/page/ItemStyleControls";
import type { Item, ItemStyle } from "../../../src/features/page/pageModel";

i18n.load("en", {});
i18n.activate("en");
Element.prototype.scrollIntoView ??= () => {}; // jsdom has none; Select calls it
afterEach(cleanup);

const show = (type: Item["type"], style: ItemStyle | undefined, onChange = vi.fn()) => {
  render(<I18nProvider i18n={i18n}><ItemStyleControls type={type} style={style} onChange={onChange} /></I18nProvider>);
  return onChange;
};

describe("ItemStyleControls", () => {
  it("offers text settings only to items that draw text", () => {
    show("mode_icon", undefined);
    expect(screen.queryByRole("slider", { name: "Size" })).toBeNull();
    expect(screen.queryByRole("switch", { name: "Text color" })).toBeNull();
    expect(screen.getByRole("switch", { name: "Background" })).toBeTruthy();
  });

  it("drops the size key when the size goes back to 100%", () => {
    const onChange = show("text", { size: 1.5, weight: 700 });
    const size = screen.getByRole("slider", { name: "Size" });
    fireEvent.change(size, { target: { value: "1" } });
    fireEvent.keyUp(size);
    expect(onChange).toHaveBeenCalledWith({ weight: 700 });
  });

  it("drops the weight key on Default, and passes undefined when nothing is left", () => {
    const onChange = show("text", { weight: 900 });
    fireEvent.click(screen.getByRole("combobox", { name: "Weight" }));
    fireEvent.click(screen.getByRole("option", { name: "Default" }));
    expect(onChange).toHaveBeenCalledWith(undefined);
  });
});
