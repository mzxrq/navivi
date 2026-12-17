export type PendingImport = { kind: "route"; path: string } | { kind: "files"; paths: string[] };

let pending: PendingImport | null = null;

export function setPendingImport(value: PendingImport | null) {
  pending = value;
}

export function takePendingImport(): PendingImport | null {
  const value = pending;
  pending = null;
  return value;
}

// The start tile "GPS file" opens the New project dialog with its file picker already shown.
let startWith: "route" | null = null;

export function setNewProjectStart(value: "route" | null) {
  startWith = value;
}

export function takeNewProjectStart(): "route" | null {
  const value = startWith;
  startWith = null;
  return value;
}
