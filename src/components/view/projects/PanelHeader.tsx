import type { ReactNode } from "react";

export function PanelHeader({ children, count, aside }: { children: ReactNode; count?: number; aside?: ReactNode }) {
  return (
    <div className="flex h-6 shrink-0 items-center gap-2 text-sm font-semibold text-zinc-900 dark:text-zinc-100">
      <span className="size-2 shrink-0 rounded-full bg-navi" />
      <span className="min-w-0 flex-1 truncate">
        {children}
        {count !== undefined && <span className="ml-2 font-normal text-zinc-600 dark:text-zinc-400">{count}</span>}
      </span>
      {aside}
    </div>
  );
}
