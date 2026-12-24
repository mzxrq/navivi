export const panel = "flex min-h-0 flex-col gap-3 rounded-[20px] bg-panel p-4";

export const focusRing =
  "outline-none focus-visible:ring-2 focus-visible:ring-zinc-900 focus-visible:ring-offset-2 focus-visible:ring-offset-panel dark:focus-visible:ring-white";

const pill = `inline-flex shrink-0 items-center justify-center gap-2 rounded-full text-center transition ${focusRing} disabled:opacity-50`;

export const accentPill = `${pill} bg-navi font-bold text-on-accent hover:brightness-110`;
export const raisedPill = `${pill} bg-raised font-semibold text-zinc-800 hover:brightness-95 dark:text-zinc-100 dark:hover:brightness-125`;
export const panelPill = `${pill} bg-panel font-semibold text-zinc-800 hover:brightness-95 dark:text-zinc-100 dark:hover:brightness-125`;

export const mutedText = "text-zinc-600 dark:text-zinc-400";
export const roundButton = `${panelPill} group/tool relative size-10`;
/** A bar that floats over the map, and a button in it. */
export const floatBar = "rounded-3xl bg-panel/95 shadow-sm backdrop-blur-md";
export const floatButton = (on: boolean) =>
  `flex h-10 min-w-10 shrink-0 items-center justify-center gap-1.5 rounded-full text-[13px] font-medium transition-colors ${focusRing} ${on ? "bg-navi text-on-accent" : "text-zinc-700 hover:bg-raised dark:text-zinc-300"}`;
