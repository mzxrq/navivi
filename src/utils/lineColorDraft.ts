import { useSyncExternalStore } from "react";

type Draft = { id: string; color: [number, number, number] } | null;

// The color being dragged in the picker: the live map shows it, and only the last one becomes a change to the stop.
let draft: Draft = null;
const listeners = new Set<() => void>();
export function setLineColorDraft(next: Draft) {
  draft = next;
  listeners.forEach((l) => l());
}
export const useLineColorDraft = () => useSyncExternalStore((l) => (listeners.add(l), () => void listeners.delete(l)), () => draft);
