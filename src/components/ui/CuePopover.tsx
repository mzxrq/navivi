import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { t } from "@lingui/core/macro";
import { cueValue, setCueValue } from "../../utils/cues";
import { Select } from "./Select";
import { Trash2 } from "./icons";

const field =
  "h-8 min-w-0 px-2.5 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[12px] text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi";

interface Props {
  tag: string;
  at: DOMRect;
  streetViewNames: string[];
  photoNames: string[];
  onRetag: (tag: string) => void;
  onDelete: () => void;
  onClose: () => void;
}

/** What a piece can be changed into, and Delete. */
export function CuePopover({ tag, at, streetViewNames, photoNames, onRetag, onDelete, onClose }: Props) {
  const current = cueValue(tag);
  const [draft, setDraft] = useState(current?.value ?? "");
  const [photo, setPhoto] = useState(current?.photo ?? "");
  const root = useRef<HTMLDivElement>(null);

  const cancelled = useRef(false);

  const commit = (value = draft, number = photo) => {
    if (cancelled.current) return;
    const next = setCueValue(tag, value, number);
    if (next === null) {
      setDraft(current?.value ?? "");
      setPhoto(current?.photo ?? "");
    } else if (next !== tag) onRetag(next);
  };

  // A press outside closes it; what was typed is written first, as the field may never get its blur.
  const leave = useRef(() => {});
  leave.current = () => {
    if (current) commit();
    onClose(); // the textarea's blur is what saves the script
  };
  useEffect(() => {
    const away = (e: MouseEvent) => {
      const target = e.target as Element;
      if (!root.current?.contains(target) && !target.closest?.('[role="listbox"]')) leave.current();
    };
    document.addEventListener("mousedown", away, true);
    return () => document.removeEventListener("mousedown", away, true);
  }, []);
  useEffect(() => {
    root.current?.querySelector<HTMLElement>("input, button")?.focus();
  }, []);

  const keys = (e: KeyboardEvent) => {
    e.stopPropagation(); // the stop editor and the render screen listen for these too
    const done = e.key === "Enter" && e.target instanceof HTMLInputElement;
    if (e.key !== "Escape" && !done) return;
    e.preventDefault(); // focus goes to the textarea, which would otherwise take the key
    if (done) commit();
    else cancelled.current = true; // moving focus blurs the field, which would write it
    onClose();
  };
  const input = (label: string, value: string, set: (v: string) => void, type: "number" | "text", min?: number) => (
    <input type={type} min={min} aria-label={label} placeholder={label} value={value} onChange={(e) => set(e.target.value)} onBlur={(e) => !root.current?.contains(e.relatedTarget) && commit()} className={`${field} w-28`} />
  );
  const choices = (names: string[], first?: { value: string; label: string }) => [
    ...(first ? [first] : []),
    ...(draft && !names.includes(draft) ? [draft, ...names] : names).map((name) => ({ value: name, label: name })),
  ];
  const pick = (value: string) => {
    setDraft(value);
    commit(value);
  };

  const below = at.bottom + 200 < window.innerHeight;
  return createPortal(
    <div
      ref={root}
      role="dialog"
      aria-label={tag}
      onKeyDown={keys}
      onClick={(e) => e.stopPropagation()}
      style={{ position: "fixed", zIndex: 100000, left: Math.max(8, Math.min(at.left, window.innerWidth - 240)), ...(below ? { top: at.bottom + 4 } : { bottom: window.innerHeight - at.top + 4 }) }}
      className="flex items-center gap-1.5 p-1.5 rounded-xl border border-zinc-200 dark:border-white/10 bg-white dark:bg-zinc-900 shadow-lg"
    >
      {current?.field === "stop" && input(t`Stop number`, draft, setDraft, "number", 1)}
      {current?.field === "at" && input(t`Turn (3) or percent (50%)`, draft, setDraft, "text")}
      {current?.field === "seconds" && input(t`Seconds`, draft, setDraft, "number", 0)}
      {current?.field === "view" && <Select label={t`Street view`} className="w-44" value={draft} onChange={pick} options={choices(streetViewNames, { value: "", label: t`Next one` })} />}
      {current?.field === "photo" && (
        <>
          <Select label={t`Photo`} className="w-44" value={draft} onChange={pick} options={choices(photoNames)} />
          {input(t`Photo number`, photo, setPhoto, "number", 1)}
        </>
      )}
      <button type="button" aria-label={t`Delete`} title={t`Delete`} onClick={onDelete} className="w-8 h-8 shrink-0 flex items-center justify-center rounded-lg text-zinc-500 hover:text-red-500 hover:bg-red-500/10 transition-colors">
        <Trash2 className="w-3.5 h-3.5" />
      </button>
    </div>,
    document.body,
  );
}
