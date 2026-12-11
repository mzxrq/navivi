import { useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode, type Ref, type RefObject, type SyntheticEvent, type TextareaHTMLAttributes } from "react";
import { deleteAt, deleteCue, findCues, insertCue, moveCue, retagCue, snapCaret } from "../../utils/cues";
import { CuePopover } from "./CuePopover";
import { nextStopNumber } from "../../utils/overviewScript";
import { CUE_GROUPS, cueGroup, cueHint, getCueGroupLabels, getCueHints, type CueTag } from "./cueTags";

export interface CueEditor {
  el: HTMLTextAreaElement | null;
  insert(tag: string): void;
  drop(tag: string, x: number, y: number): void;
  /** Shows where `drop` at that point would put it; null hides the bar. */
  hover(point: { x: number; y: number } | null): void;
}

type Props = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "value" | "onChange"> & {
  value: string;
  onChange: (value: string) => void;
  ref?: Ref<CueEditor>;
  wrapperClassName?: string;
  streetViewNames?: string[];
  photoNames?: string[];
};

// What decides where a character lands: copied from the textarea, whatever its classes are.
const COPIED = [
  "boxSizing", "width", "height", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
  "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth",
  "fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "wordSpacing", "lineHeight",
  "textAlign", "textIndent", "textTransform", "whiteSpace", "wordBreak", "overflowWrap", "lineBreak", "tabSize",
] as const;

/** The index into the script of the character boundary at a screen point, or null outside the layer. */
export function offsetFromPoint(layer: HTMLElement, x: number, y: number): number | null {
  const before = layer.style.pointerEvents;
  layer.style.pointerEvents = "auto";
  const position = document.caretPositionFromPoint?.(x, y);
  const range = position ? null : document.caretRangeFromPoint?.(x, y);
  layer.style.pointerEvents = before;
  const node = position?.offsetNode ?? range?.startContainer;
  if (!node || !layer.contains(node)) return null;
  const upTo = document.createRange();
  upTo.setStart(layer, 0);
  upTo.setEnd(node, position?.offset ?? range!.startOffset);
  return Math.min(upTo.toString().length, (layer.textContent?.length ?? 1) - 1);
}

/** Writes `next` into the textarea as one native edit, so Ctrl+Z undoes it. */
export function replaceText(el: HTMLTextAreaElement, next: string, onChange: (v: string) => void) {
  el.focus(); // first: leaving the popover's field makes it write its own value
  const old = el.value;
  if (next === old) return;
  let head = 0;
  while (head < old.length && head < next.length && old[head] === next[head]) head++;
  let tail = 0;
  while (tail < old.length - head && tail < next.length - head && old[old.length - 1 - tail] === next[next.length - 1 - tail]) tail++;
  const middle = next.slice(head, next.length - tail);
  el.setSelectionRange(head, old.length - tail);
  if (!document.execCommand?.(middle ? "insertText" : "delete", false, middle)) onChange(next);
}

export function CueTextarea({ value, onChange, ref, wrapperClassName = "", className = "", streetViewNames = [], photoNames = [], onScroll, onKeyDown, onSelect, onCompositionStart, onCompositionEnd, ...rest }: Props) {
  const area = useRef<HTMLTextAreaElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const composing = useRef(false);
  const drag = useRef<{ index: number; x: number; y: number; moved: boolean } | null>(null);
  const [dropAt, setDropAt] = useState<number | null>(null);
  // The open popover belongs to one script: a change from anywhere else closes it.
  const [open, setOpen] = useState<{ index: number; at: DOMRect; script: string } | null>(null);
  const dragged = useRef(false);
  const editing = useRef(false);
  const lastSelection = useRef<[number, number]>([0, 0]);
  const byKey = useRef(false); // arrow keys step over a piece; a click goes to its nearer edge
  const locked = () => composing.current || !!rest.readOnly || !!rest.disabled;
  const apply = (next: string) => {
    if (!area.current || next === value) return;
    editing.current = true; // the edit selects inside a piece; don't snap that
    replaceText(area.current, next, onChange);
    editing.current = false;
  };
  const caretTo = (caret: number) =>
    requestAnimationFrame(() => {
      area.current?.focus();
      area.current?.setSelectionRange(caret, caret);
    });
  const openAt = (index: number, piece: Element) => {
    if (!locked()) setOpen({ index, at: piece.getBoundingClientRect(), script: value });
  };
  const edit = (next: string) => {
    if (locked()) return;
    setOpen((o) => o && { ...o, script: next });
    apply(next);
  };

  const measure = () => {
    const el = area.current;
    const over = layer.current;
    if (!el || !over) return;
    const style = getComputedStyle(el);
    for (const key of COPIED) over.style[key] = style[key];
    over.style.left = `${el.offsetLeft}px`;
    over.style.top = `${el.offsetTop}px`;
    over.scrollTop = el.scrollTop;
  };
  useLayoutEffect(measure);
  useEffect(() => {
    if (!area.current || typeof ResizeObserver === "undefined") return;
    const watcher = new ResizeObserver(measure);
    watcher.observe(area.current);
    return () => watcher.disconnect();
  }, []);

  const insertAt = (tag: string, from: number, to: number) => {
    const next = insertCue(value, tag, from, to);
    apply(next.text);
    caretTo(next.caret);
  };
  // The index a screen point stands for, or null outside the box.
  const spotAt = (x: number, y: number) => {
    const el = area.current;
    if (!el || !layer.current || locked()) return null;
    const box = el.getBoundingClientRect();
    if (x < box.left || x > box.right || y < box.top || y > box.bottom) return null;
    const at = offsetFromPoint(layer.current, x, y);
    return at === null ? null : snapCaret(value, at);
  };
  useImperativeHandle(ref, () => ({
    el: area.current,
    insert(tag) {
      const el = area.current;
      if (el && !locked()) insertAt(tag, el.selectionStart, el.selectionEnd);
    },
    drop(tag, x, y) {
      setDropAt(null);
      const spot = spotAt(x, y);
      if (spot !== null) insertAt(tag, spot, spot);
    },
    hover(point) {
      setDropAt(point ? spotAt(point.x, point.y) : null);
    },
  }));

  const press = (index: number) => (e: PointerEvent<HTMLElement>) => {
    dragged.current = false;
    if (e.button !== 0) return;
    e.preventDefault();
    if (locked()) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    drag.current = { index, x: e.clientX, y: e.clientY, moved: false };
  };
  const target = (e: PointerEvent) => (layer.current ? offsetFromPoint(layer.current, e.clientX, e.clientY) : null);
  const move = (e: PointerEvent) => {
    const d = drag.current;
    if (!d || (!d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) <= 4)) return;
    d.moved = true;
    const at = target(e);
    // A spot where nothing would move (its own place, or across its pair) shows no bar.
    setDropAt(at === null || moveCue(value, d.index, at) === value ? null : snapCaret(value, at));
  };
  const cancel = () => {
    drag.current = null;
    setDropAt(null);
  };
  const release = (e: PointerEvent) => {
    const d = drag.current;
    cancel();
    if (!d?.moved) return;
    dragged.current = true;
    const at = target(e);
    if (at !== null) apply(moveCue(value, d.index, at));
  };

  const keys = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    byKey.current = true;
    onKeyDown?.(e);
    if (e.key === "Escape" && open) {
      e.stopPropagation();
      setOpen(null);
    }
    const dir = e.key === "Backspace" ? "back" : e.key === "Delete" ? "forward" : null;
    const el = e.currentTarget;
    if (!dir || e.defaultPrevented || e.ctrlKey || e.altKey || locked() || el.selectionStart !== el.selectionEnd) return;
    const result = deleteAt(value, el.selectionStart, dir);
    if (!result) return;
    e.preventDefault();
    apply(result.text);
    caretTo(result.caret);
  };
  const select = (e: SyntheticEvent<HTMLTextAreaElement>) => {
    onSelect?.(e);
    const el = e.currentTarget;
    if (composing.current || editing.current) return;
    const { selectionStart: from, selectionEnd: to } = el;
    const [lastFrom, lastTo] = byKey.current ? lastSelection.current : [undefined, undefined];
    const start = snapCaret(value, from, lastFrom);
    const end = from === to ? start : snapCaret(value, to, lastTo);
    if (start !== from || end !== to) el.setSelectionRange(start, end, el.selectionDirection);
    lastSelection.current = [start, end];
  };

  const pieces: ReactNode[] = [];
  let done = 0;
  const text = (from: number, to: number) => pieces.push(<span key={`t${from}`} aria-hidden>{value.slice(from, to)}</span>);
  // The plain text up to `to`, with the drop bar inside it when that is where the piece would land.
  const plain = (to: number) => {
    if (dropAt === null || dropAt < done || dropAt > to) return text(done, to);
    text(done, dropAt);
    pieces.push(<span key="drop" data-drop aria-hidden className="cue-drop" />);
    if (dropAt < to) text(dropAt, to);
  };
  findCues(value).forEach((cue, i) => {
    plain(cue.from);
    pieces.push(
      <span
        key={i}
        role="button"
        aria-label={cue.tag}
        title={cueHint(cue.tag)}
        data-group={cueGroup(cue.tag)}
        className="cue-piece cue-placed pointer-events-auto cursor-grab select-none"
        onPointerDown={press(i)}
        onPointerMove={move}
        onPointerUp={release}
        onPointerCancel={cancel}
        tabIndex={0}
        onClick={(e) => {
          e.preventDefault();
          if (!dragged.current) openAt(i, e.currentTarget);
          dragged.current = false;
        }}
        onContextMenu={(e) => {
          e.preventDefault();
          e.stopPropagation();
          openAt(i, e.currentTarget);
        }}
        onKeyDown={(e) => {
          if (e.key !== "Tab") e.stopPropagation(); // the map's Ctrl+Z and tool keys must not act on a piece
          if (e.key !== "Enter" && e.key !== " ") return;
          e.preventDefault();
          openAt(i, e.currentTarget);
        }}
      >
        <span className="text-transparent">{"{"}</span>
        {cue.tag}
        <span className="text-transparent">{"}"}</span>
      </span>,
    );
    done = cue.to;
  });
  plain(value.length);
  const opened = open && open.script === value ? findCues(value)[open.index] : undefined;

  return (
    <div className={`relative flex flex-col ${wrapperClassName}`}>
      <textarea
        {...rest}
        ref={area}
        value={value}
        className={`[scrollbar-gutter:stable] ${className}`}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={keys}
        onMouseDown={(e) => {
          byKey.current = false;
          rest.onMouseDown?.(e);
        }}
        onSelect={select}
        onScroll={(e) => {
          if (layer.current) layer.current.scrollTop = e.currentTarget.scrollTop;
          onScroll?.(e);
        }}
        onCompositionStart={(e) => {
          composing.current = true;
          onCompositionStart?.(e);
        }}
        onCompositionEnd={(e) => {
          composing.current = false;
          onCompositionEnd?.(e);
        }}
      />
      <div
        ref={layer}
        className={`absolute overflow-hidden border-solid border-transparent text-transparent pointer-events-none [scrollbar-gutter:stable] ${className.includes("custom-scrollbar") ? "custom-scrollbar" : ""}`}
      >
        {pieces}
        {"\u200b"}
      </div>
      {open && opened && !locked() && (
        <CuePopover
          key={open.index}
          tag={opened.tag}
          at={open.at}
          streetViewNames={streetViewNames}
          photoNames={photoNames}
          onRetag={(tag) => edit(retagCue(value, open.index, tag))}
          onDelete={() => {
            edit(deleteCue(value, open.index));
            setOpen(null);
            area.current?.focus();
          }}
          onClose={() => {
            setOpen(null);
            area.current?.focus();
          }}
        />
      )}
    </div>
  );
}

interface TrayProps {
  cues: CueTag[];
  editor: RefObject<CueEditor | null>;
  text: string;
  photoNames?: string[];
}

/** The pieces not placed yet: click puts one at the caret, dragging drops it where the bar shows. */
export function CueTray({ cues, editor, text, photoNames = [] }: TrayProps) {
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const dragged = useRef(false);
  const photo = photoNames.find((name) => !/[{}]/.test(name));
  // The tag a button writes; null hides the button, as the voice would read an empty value.
  const written = (tag: CueTag) => (tag === "n" ? String(nextStopNumber(text)) : tag === "photo" ? (photo ? `photo:${photo}` : null) : tag);
  const cancel = () => {
    drag.current = null;
    editor.current?.hover(null);
  };
  const button = (tag: CueTag) => {
    const marker = written(tag);
    if (marker === null) return null;
        return (
          <button
            key={tag}
            type="button"
            title={getCueHints()[tag]}
            aria-label={getCueHints()[tag]}
            data-group={cueGroup(tag)}
            className="cue-piece inline-flex h-6 items-center gap-1.5 px-2 rounded-md whitespace-nowrap border border-zinc-200 dark:border-white/10 text-[11px] text-zinc-700 dark:text-zinc-200 hover:bg-zinc-50 dark:hover:bg-white/5 cursor-grab touch-none transition-colors"
            onMouseDown={(e) => e.preventDefault()}
            onPointerDown={(e) => {
              dragged.current = false;
              if (e.button !== 0) return;
              e.currentTarget.setPointerCapture?.(e.pointerId);
              drag.current = { x: e.clientX, y: e.clientY, moved: false };
            }}
            onPointerMove={(e) => {
              const d = drag.current;
              if (!d || (!d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) <= 4)) return;
              d.moved = true;
              editor.current?.hover({ x: e.clientX, y: e.clientY });
            }}
            onPointerUp={(e) => {
              if (drag.current?.moved) {
                dragged.current = true;
                editor.current?.drop(marker, e.clientX, e.clientY);
              }
              cancel();
            }}
            onPointerCancel={cancel}
            onClick={() => {
              if (!dragged.current) editor.current?.insert(marker);
              dragged.current = false;
            }}
          >
            <span aria-hidden className="cue-dot w-1.5 h-1.5 rounded-xs" />
            {tag}
          </button>
        );
  };
  return (
    <>
      {CUE_GROUPS.map((group) => {
        const buttons = cues.filter((tag) => cueGroup(tag) === group && written(tag) !== null);
        return (
          buttons.length > 0 && (
            <span key={group} className="inline-flex flex-wrap items-center gap-1 mr-2">
              <span className="text-[11px] font-medium text-zinc-500">{getCueGroupLabels()[group]}</span>
              {buttons.map(button)}
            </span>
          )
        );
      })}
    </>
  );
}
