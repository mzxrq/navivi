// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProjectsPanel } from "../../../src/components/view/projects/ProjectsPanel";
import { movedIndex } from "../../../src/components/view/projects/selection";
import type { RecentProjects } from "../../../src/types";

i18n.load("en", {});
i18n.activate("en");

afterEach(cleanup);

const projects: RecentProjects[] = [
  { name: "Shirahama", path: "C:/p/shirahama", lastOpened: Date.now() },
  { name: "Arashiyama", path: "C:/p/arashiyama", lastOpened: Date.now() },
];

function Harness({ onOpen }: { onOpen: (p: RecentProjects) => void }) {
  const [selectedPath, setSelectedPath] = useState<string | undefined>(projects[0].path);
  return (
    <I18nProvider i18n={i18n}>
      <ProjectsPanel
        projects={projects}
        stats={{}}
        selectedPath={selectedPath}
        viewMode="grid"
        onViewMode={() => {}}
        onSelect={(p) => setSelectedPath(p.path)}
        onOpen={onOpen}
        onContextMenu={() => {}}
        onMoreMenu={() => {}}
        onNew={() => {}}
      />
    </I18nProvider>
  );
}

const card = (name: string) => screen.getByText(name).closest("[role=option]") as HTMLElement;

describe("ProjectsPanel", () => {
  it("a click selects a project and does not open it", () => {
    const onOpen = vi.fn();
    render(<Harness onOpen={onOpen} />);
    fireEvent.click(card("Arashiyama"));
    expect(card("Arashiyama").getAttribute("aria-selected")).toBe("true");
    expect(card("Shirahama").getAttribute("aria-selected")).toBe("false");
    expect(onOpen).not.toHaveBeenCalled();
  });

  it("a double click or Enter opens it", () => {
    const onOpen = vi.fn();
    render(<Harness onOpen={onOpen} />);
    fireEvent.doubleClick(card("Arashiyama"));
    expect(onOpen).toHaveBeenLastCalledWith(projects[1]);
    fireEvent.keyDown(card("Shirahama"), { key: "Enter" });
    expect(onOpen).toHaveBeenLastCalledWith(projects[0]);
  });

  it("Enter on the more-actions button does not open the project", () => {
    const onOpen = vi.fn();
    render(<Harness onOpen={onOpen} />);
    const more = card("Shirahama").querySelector("button[aria-label='More actions']") as HTMLElement;
    fireEvent.keyDown(more, { key: "Enter" });
    expect(onOpen).not.toHaveBeenCalled();
  });

  it("the search field narrows the list", () => {
    render(<Harness onOpen={() => {}} />);
    fireEvent.change(screen.getByRole("searchbox", { name: "Search projects" }), { target: { value: "arashi" } });
    expect(screen.queryByText("Shirahama")).toBeNull();
    expect(screen.getByText("Arashiyama")).toBeTruthy();
  });
});

describe("movedIndex", () => {
  it("moves by one or by a row and stops at the edges", () => {
    expect(movedIndex("ArrowRight", 0, 6, 3)).toBe(1);
    expect(movedIndex("ArrowDown", 1, 6, 3)).toBe(4);
    expect(movedIndex("ArrowUp", 1, 6, 3)).toBeNull();
    expect(movedIndex("ArrowRight", 5, 6, 3)).toBeNull();
    expect(movedIndex("a", 0, 6, 3)).toBeNull();
  });
});
