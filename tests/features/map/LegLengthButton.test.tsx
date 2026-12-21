// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const updateWaypoint = vi.fn();
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ updateWaypoint, setIsDirty: vi.fn() }) }));

import { LegLengthButton, clampLegSeconds } from "../../../src/features/map/components/LegLengthButton";
import type { Waypoint } from "../../../src/types";

i18n.load("en", {});
i18n.activate("en");
afterEach(() => {
  cleanup();
  updateWaypoint.mockClear();
});

const wp = (legSeconds?: number) => ({ id: "a", routeMode: "walking", legSeconds }) as unknown as Waypoint;
const show = (w: Waypoint) => render(<I18nProvider i18n={i18n}><LegLengthButton wp={w} /></I18nProvider>);

describe("LegLengthButton", () => {
  it("keeps a length between 2 and 600 seconds", () => {
    expect(clampLegSeconds(0.4)).toBe(2);
    expect(clampLegSeconds(12.34)).toBe(12.3);
    expect(clampLegSeconds(5000)).toBe(600);
  });

  it("reads Automatic until a length is set, then sets 10 seconds", () => {
    show(wp());
    fireEvent.click(screen.getByRole("button", { name: "Automatic" }));
    fireEvent.click(screen.getByRole("menuitemradio", { name: "Set length" }));
    expect(updateWaypoint).toHaveBeenCalledWith("a", { legSeconds: 10 });
  });

  it("a typed length is clamped and saved; Automatic clears it", () => {
    show(wp(8));
    fireEvent.click(screen.getByRole("button", { name: "8 seconds" }));
    const box = screen.getByRole("spinbutton");
    fireEvent.change(box, { target: { value: "900" } });
    fireEvent.blur(box);
    expect(updateWaypoint).toHaveBeenCalledWith("a", { legSeconds: 600 });
    fireEvent.click(screen.getByRole("menuitemradio", { name: "Automatic" }));
    expect(updateWaypoint).toHaveBeenLastCalledWith("a", { legSeconds: undefined });
  });
});
