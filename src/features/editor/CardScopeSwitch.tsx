import { useSyncExternalStore } from "react";
import { t } from "@lingui/core/macro";
import { Segmented } from "../../components/ui/Segmented";
import { db } from "../../services/db";

export type CardScope = "leg" | "all";
const KEY = "card_edit_scope";

// Where a card edit lands, kept across sessions in the app settings; "leg" until the saved choice is read.
let scope: CardScope = "leg";
const listeners = new Set<() => void>();
let loaded = false;
let chosen = false; // the person picked before the saved value arrived: theirs wins
const load = () => {
  if (loaded) return;
  loaded = true;
  db.appSettings.get<string>(KEY).then((v) => { if (v === "all" && !chosen) setCardScope("all", false); }).catch(() => {});
};

export const getCardScope = (): CardScope => scope;
export function setCardScope(next: CardScope, save = true) {
  scope = next;
  if (save) chosen = true;
  listeners.forEach((fn) => fn());
  if (save) db.appSettings.set(KEY, next).catch((e) => console.error("Could not save the card setting:", e));
}
export function useCardScope(): CardScope {
  load();
  return useSyncExternalStore((fn) => (listeners.add(fn), () => void listeners.delete(fn)), () => scope);
}

/** "Apply to: This leg | All legs": which legs a card edit (move, resize, hide) reaches. */
export function CardScopeSwitch({ className = "" }: { className?: string }) {
  const value = useCardScope();
  return (
    <Segmented<CardScope>
      compact
      className={className}
      label={t`Apply to`}
      value={value}
      onChange={(v) => setCardScope(v)}
      options={[{ id: "leg", label: t`This leg` }, { id: "all", label: t`All legs` }]}
    />
  );
}
