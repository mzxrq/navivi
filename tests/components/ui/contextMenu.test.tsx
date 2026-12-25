// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { ContextMenu } from "../../../src/components/ui/ContextMenu";
import { openContextMenu, type MenuEntry } from "../../../src/components/ui/menuItems";

const moved = vi.fn();
const fields: MenuEntry = { type: "panel", render: () => (<><button type="button">One</button><input type="range" aria-label="Size" onChange={moved} /></>) };
const open = (...items: MenuEntry[]) => {
  render(<I18nProvider i18n={i18n}><ContextMenu /></I18nProvider>);
  act(() => openContextMenu({ clientX: 5, clientY: 5 }, items));
};

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  moved.mockClear();
});
afterEach(cleanup);

it("fields stay open while they are used, and close on Esc or a press outside", () => {
  open(fields);
  fireEvent.click(screen.getByRole("button", { name: "One" }));
  fireEvent.change(screen.getByRole("slider"), { target: { value: "70" } });
  expect(moved).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("menu")).toBeTruthy();
  fireEvent.keyDown(screen.getByRole("slider"), { key: "Escape" });
  expect(screen.queryByRole("menu")).toBeNull();
  act(() => openContextMenu({ clientX: 5, clientY: 5 }, [fields]));
  fireEvent.mouseDown(document.body);
  expect(screen.queryByRole("menu")).toBeNull();
});

it("a slider keeps the mouse and its arrow keys, and the editor behind hears neither", () => {
  open(fields);
  const slider = screen.getByRole("slider");
  const behind = vi.fn();
  window.addEventListener("keydown", behind);
  slider.focus();
  expect(fireEvent.mouseDown(slider)).toBe(true); // not prevented: it can be dragged
  expect(fireEvent.keyDown(slider, { key: "ArrowLeft" })).toBe(true);
  expect(fireEvent.keyDown(slider, { key: "ArrowUp" })).toBe(true);
  expect(behind).not.toHaveBeenCalled();
  window.removeEventListener("keydown", behind);
  expect(document.activeElement).toBe(slider);
});

it("Tab goes round inside the fields", () => {
  open(fields);
  const [one, slider] = [screen.getByRole("button", { name: "One" }), screen.getByRole("slider")];
  one.focus();
  fireEvent.keyDown(one, { key: "Tab" });
  expect(document.activeElement).toBe(slider);
  fireEvent.keyDown(slider, { key: "Tab" });
  expect(document.activeElement).toBe(one);
  fireEvent.keyDown(one, { key: "Tab", shiftKey: true });
  expect(document.activeElement).toBe(slider);
});

it("fields open beside their entry", () => {
  open({ label: "Transition", submenu: [fields] });
  fireEvent.click(screen.getByRole("menuitem", { name: "Transition" }));
  expect(screen.getByRole("slider", { name: "Size" })).toBeTruthy();
});
