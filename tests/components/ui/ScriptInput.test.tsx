// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../../../src/services/sidecar", () => ({ callSidecar: vi.fn() }));
vi.mock("../../../src/services/ollamaApi", () => ({ warmUpModel: vi.fn() }));
vi.mock("../../../src/services/ai/engine", () => ({ aiEngine: () => "ollama" }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ settings: {}, updateSettings: vi.fn(), setIsDirty: vi.fn() }) }));

import { ScriptInput, insertCue } from "../../../src/components/ui/ScriptInput";

i18n.load("en", {});
i18n.activate("en");
afterEach(cleanup);

describe("insertCue", () => {
  it("puts the tag at the caret and moves the caret behind it", () => {
    expect(insertCue("ABCD", "start", 2, 2)).toEqual({ text: "AB{start}CD", caret: 9 });
  });

  it("replaces a selection and clamps a caret past the end", () => {
    expect(insertCue("ABCD", "end", 1, 3).text).toBe("A{end}D");
    expect(insertCue("AB", "arrive", 99, 99).text).toBe("AB{arrive}");
  });

  it("wraps a selection in a pace pair, or puts an empty pair at the caret", () => {
    expect(insertCue("A slow bit.", "slow", 2, 10)).toEqual({ text: "A {slow}slow bit{/slow}.", caret: 16 });
    expect(insertCue("AB", "stop", 1, 1)).toEqual({ text: "A{stop}{/stop}B", caret: 7 });
  });
});

describe("ScriptInput cue buttons", () => {
  const show = (props: Partial<Parameters<typeof ScriptInput>[0]> = {}) => {
    const onChange = vi.fn();
    render(
      <I18nProvider i18n={i18n}>
        <ScriptInput showLabel={false} value="こんにちは" onChange={onChange} onGenerate={vi.fn()} isGenerating={false} {...props} />
      </I18nProvider>,
    );
    return { onChange, box: screen.getByRole("textbox") as HTMLTextAreaElement };
  };

  it("offers start, arrive and end, each with a tooltip", () => {
    show();
    expect(screen.getByRole("button", { name: /walk starts moving/ }).textContent).toBe("start");
    expect(screen.getByRole("button", { name: /nearly at the stop/ }).textContent).toBe("arrive");
    expect(screen.getByRole("button", { name: /stop is reached/ }).textContent).toBe("end");
  });

  it("inserts at the caret and saves the script with the tag in it", () => {
    const { box, onChange } = show();
    box.setSelectionRange(2, 2);
    fireEvent.click(screen.getByRole("button", { name: /walk starts moving/ }));
    expect(box.value).toBe("こん{start}にちは");
    fireEvent.blur(box);
    expect(onChange).toHaveBeenCalledWith("こん{start}にちは");
  });

  it("offers a photo cue only when a stop has a photo", () => {
    show({ cues: ["photo"] });
    expect(screen.queryByRole("button", { name: /photo shows in the intro/ })).toBeNull();
    cleanup();
    const { box } = show({ cues: ["photo"], photoNames: ["加太駅"] });
    box.setSelectionRange(0, 0);
    fireEvent.click(screen.getByRole("button", { name: /photo shows in the intro/ }));
    expect(box.value).toBe("{photo:加太駅}こんにちは");
  });

  it("groups the tray by kind, and a placed piece carries its group's color", () => {
    show({ value: "{slow}あ{/slow}{at 50%}", cues: ["start", "slow", "fast"] });
    expect(screen.getByText("Walk").parentElement!.textContent).toBe("Walkstart");
    expect(screen.getByText("Pace").parentElement!.textContent).toBe("Paceslowfast");
    expect(screen.queryByText("Timing")).toBeNull(); // no empty group
    expect(screen.getByRole("button", { name: "/slow" }).dataset.group).toBe("pace");
    expect(screen.getByRole("button", { name: "at 50%" }).dataset.group).toBe("timing");
  });

  it("hides the buttons while the script is being written", () => {
    show({ isGenerating: true });
    expect(screen.queryByRole("button", { name: /walk starts moving/ })).toBeNull();
  });
});

describe("ScriptInput Auto-Write", () => {
  const show = (props: Partial<Parameters<typeof ScriptInput>[0]>) => {
    const onGenerate = vi.fn();
    render(
      <I18nProvider i18n={i18n}>
        <ScriptInput showLabel={false} value="" onChange={vi.fn()} onGenerate={onGenerate} isGenerating={false} aiEnabled {...props} />
      </I18nProvider>,
    );
    return { onGenerate, button: screen.getByRole("button", { name: "Auto-Write" }) as HTMLButtonElement };
  };

  it("needs a prompt, unless the text comes from elsewhere", () => {
    expect(show({}).button.disabled).toBe(true);
    cleanup();
    const { button, onGenerate } = show({ promptOptional: true });
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    expect(onGenerate).toHaveBeenCalled();
  });
});
