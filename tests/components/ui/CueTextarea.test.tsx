// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { type CueEditor, CueTextarea } from "../../../src/components/ui/CueTextarea";

i18n.load("en", {});
i18n.activate("en");
afterEach(cleanup);

describe("CueTextarea pieces", () => {
  it("shows one piece per cue and leaves unknown words alone", () => {
    render(<CueTextarea value="{start}あ{unknown}{go}" onChange={vi.fn()} aria-label="s" />);
    expect(screen.getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual(["start", "go"]);
  });

  it("ignores piece edits while composing, read-only or disabled", () => {
    const ref = createRef<CueEditor>();
    const onChange = vi.fn();
    const { rerender } = render(<CueTextarea ref={ref} value="あ" onChange={onChange} />);
    fireEvent.compositionStart(screen.getByRole("textbox"));
    act(() => ref.current!.insert("end"));
    fireEvent.compositionEnd(screen.getByRole("textbox"));
    rerender(<CueTextarea ref={ref} value="あ" onChange={onChange} readOnly />);
    act(() => ref.current!.insert("end"));
    rerender(<CueTextarea ref={ref} value="あ" onChange={onChange} disabled />);
    act(() => ref.current!.insert("end"));
    expect(onChange).not.toHaveBeenCalled();
    rerender(<CueTextarea ref={ref} value="あ" onChange={onChange} />);
    act(() => ref.current!.insert("end"));
    expect(onChange).toHaveBeenCalledTimes(1);
  });

  it("keeps the caller's key handler", () => {
    const onKeyDown = vi.fn();
    render(<CueTextarea value="あ" onChange={vi.fn()} onKeyDown={onKeyDown} />);
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter", ctrlKey: true });
    expect(onKeyDown).toHaveBeenCalled();
  });

  it("marks where a dragged piece will land, and only where it can", () => {
    const { container } = render(<CueTextarea value="{end}あい" onChange={vi.fn()} />);
    const text = Array.from(container.querySelectorAll("[aria-hidden]")).pop()!.firstChild!;
    let offset = 2;
    document.caretPositionFromPoint = () => ({ offsetNode: text, offset }) as unknown as CaretPosition;
    const piece = screen.getByRole("button", { name: "end" });
    const marker = () => container.querySelector("[data-drop]");
    fireEvent.pointerDown(piece, { button: 0, clientX: 0, clientY: 0 });
    fireEvent.pointerMove(piece, { clientX: 40, clientY: 0 });
    expect(marker()?.previousSibling?.textContent).toBe("あい");
    offset = 0; // back onto its own place: nothing would move
    fireEvent.pointerMove(piece, { clientX: 41, clientY: 0 });
    expect(marker()).toBeNull();
    fireEvent.pointerUp(piece, { clientX: 41, clientY: 0 });
    expect(marker()).toBeNull();
    delete (document as { caretPositionFromPoint?: unknown }).caretPositionFromPoint;
  });
});

describe("CueTextarea popover and keyboard", () => {
  const Box = ({ start }: { start: string }) => {
    const [v, set] = useState(start);
    return <CueTextarea value={v} onChange={set} />;
  };
  const box = () => document.querySelector("textarea")!;

  it("changes a value, and refuses one the voice would read", () => {
    render(<Box start="{at 3}あ" />);
    fireEvent.click(screen.getByRole("button", { name: "at 3" }));
    const field = screen.getByDisplayValue("3");
    fireEvent.change(field, { target: { value: "1.5" } });
    fireEvent.blur(field);
    expect(box().value).toBe("{at 3}あ");
    fireEvent.change(field, { target: { value: "50%" } });
    fireEvent.blur(field);
    expect(box().value).toBe("{at 50%}あ");
  });

  it("finishes on Enter without typing into the script", () => {
    render(<Box start="{1}あ" />);
    fireEvent.click(screen.getByRole("button", { name: "1" }));
    const field = screen.getByDisplayValue("1");
    fireEvent.change(field, { target: { value: "4" } });
    expect(fireEvent.keyDown(field, { key: "Enter" })).toBe(false); // or the newline lands in the textarea
    expect(box().value).toBe("{4}あ");
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  });

  it("opens on right-click and deletes", () => {
    render(<Box start="{end}あ" />);
    expect(fireEvent.contextMenu(screen.getByRole("button", { name: "end" }))).toBe(false); // no browser menu
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(box().value).toBe("あ");
  });

  it("keeps a typed value when the press lands outside", () => {
    render(<Box start="{1}あ" />);
    fireEvent.click(screen.getByRole("button", { name: "1" }));
    fireEvent.change(screen.getByDisplayValue("1"), { target: { value: "4" } });
    fireEvent.mouseDown(document.body);
    expect(box().value).toBe("{4}あ");
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  });

  it("backspace removes one whole piece", () => {
    render(<Box start="{1}{go}" />);
    box().setSelectionRange(3, 3);
    fireEvent.keyDown(box(), { key: "Backspace" });
    expect(box().value).toBe("{go}");
  });

  it("closes the popover when the script changes underneath", () => {
    const { rerender } = render(<CueTextarea value="{end}" onChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "end" }));
    rerender(<CueTextarea value="{go}" onChange={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  });
});

describe("CueTextarea review fixes", () => {
  const Box = ({ start }: { start: string }) => {
    const [v, set] = useState(start);
    return <CueTextarea value={v} onChange={set} />;
  };
  const box = () => document.querySelector("textarea")!;
  afterEach(() => delete (document as { execCommand?: unknown }).execCommand);

  // jsdom has no execCommand; the browser's replaces the selection and fires input.
  const nativeEditing = () => {
    document.execCommand = (command: string, _ui?: boolean, text = "") => {
      const el = document.activeElement as HTMLTextAreaElement;
      const next = el.value.slice(0, el.selectionStart) + (command === "delete" ? "" : text) + el.value.slice(el.selectionEnd);
      fireEvent.input(el, { target: { value: next } });
      return true;
    };
  };

  it("writes a longer value once, not twice", () => {
    nativeEditing();
    render(<Box start="{1}あ" />);
    fireEvent.click(screen.getByRole("button", { name: "1" }));
    const field = screen.getByDisplayValue("1");
    fireEvent.change(field, { target: { value: "10" } });
    fireEvent.keyDown(field, { key: "Enter" });
    expect(box().value).toBe("{10}あ");
  });

  it("throws the typed value away on Escape", () => {
    render(<Box start="{1}あ" />);
    fireEvent.click(screen.getByRole("button", { name: "1" }));
    const field = screen.getByDisplayValue("1");
    fireEvent.change(field, { target: { value: "4" } });
    fireEvent.keyDown(field, { key: "Escape" });
    expect(box().value).toBe("{1}あ");
  });

  it("hands focus back to the script on an outside press, so the box saves", () => {
    render(<Box start="{end}あ" />);
    fireEvent.click(screen.getByRole("button", { name: "end" }));
    fireEvent.mouseDown(document.body);
    expect(document.activeElement).toBe(box());
  });

  it("keeps keys pressed on a piece away from the app's shortcuts", () => {
    const heard = vi.fn();
    window.addEventListener("keydown", heard);
    render(<Box start="{end}あ" />);
    fireEvent.keyDown(screen.getByRole("button", { name: "end" }), { key: "z", ctrlKey: true });
    window.removeEventListener("keydown", heard);
    expect(heard).not.toHaveBeenCalled();
  });
});
