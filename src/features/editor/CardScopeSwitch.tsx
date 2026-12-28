import { type ReactNode, useState, useSyncExternalStore } from "react";
import { t } from "@lingui/core/macro";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { Segmented } from "../../components/ui/Segmented";
import { db } from "../../services/db";
import type { Overlay } from "./model";

export type CardScope = "leg" | "all";
const KEY = "card_edit_scope";
const ASKED = "card_keys_asked";

// Where a card edit lands, kept across sessions in the app settings; "leg" until the saved choice is read.
let scope: CardScope = "leg";
const listeners = new Set<() => void>();
let loaded = false;
let asked = false; // whether the first keyframe on a card has asked where it goes
let chosen = false; // the person picked before the saved value arrived: theirs wins
const load = () => {
  if (loaded) return;
  loaded = true;
  db.appSettings.get<string>(KEY).then((v) => { if (v === "all" && !chosen) setCardScope("all", false); }).catch(() => {});
  db.appSettings.get<boolean>(ASKED).then((v) => { asked ||= !!v; }).catch(() => {});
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

type Edit = (id: string, patch: Partial<Overlay>) => void;

/** The way a card is changed, and the question its first keyframe asks, once: this walk or all. */
export function useCardEdit(apply: (id: string, patch: Partial<Overlay>, scope: CardScope) => void): [Edit, ReactNode] {
  load();
  const [waiting, setWaiting] = useState<Parameters<Edit> | null>(null);
  const edit: Edit = (id, patch) => {
    if (!asked && patch.keys) setWaiting([id, patch]);
    else apply(id, patch, scope);
  };
  const answer = (next: CardScope) => {
    asked = true;
    db.appSettings.set(ASKED, true).catch((e) => console.error("Could not save the card setting:", e));
    setCardScope(next);
    setWaiting(null);
    apply(...waiting!, next);
  };
  const question = waiting && (
    <Dialog
      title={t`Use these keyframes on every walk?`}
      onClose={() => setWaiting(null)}
      footer={
        <>
          <button type="button" className={dialogButton.secondary} onClick={() => answer("leg")}>{t`This leg`}</button>
          <button type="button" className={dialogButton.primary} onClick={() => answer("all")}>{t`All legs`}</button>
        </>
      }
    >
      <p className="text-[13px] text-zinc-600 dark:text-zinc-300">{t`You can change this later in Settings.`}</p>
    </Dialog>
  );
  return [edit, question];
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
