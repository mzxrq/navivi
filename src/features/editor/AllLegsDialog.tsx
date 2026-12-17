import { useState } from "react";
import { t } from "@lingui/core/macro";
import { Checkbox } from "../../components/ui/Checkbox";
import { Dialog, dialogButton } from "../../components/ui/Dialog";

export interface AllLegsChoice {
  scope: "leg" | "all";
  asDefault: boolean;
}

/** Asked after a card is moved, resized or hidden: keep it on this leg, or do the same on every leg. */
export function AllLegsDialog({ onChoose, onClose }: { onChoose: (c: AllLegsChoice) => void; onClose: () => void }) {
  const [asDefault, setAsDefault] = useState(false);
  return (
    <Dialog
      title={t`Change this on all legs?`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={dialogButton.secondary} onClick={() => onChoose({ scope: "leg", asDefault })}>{t`This leg`}</button>
          <button type="button" className={dialogButton.primary} onClick={() => onChoose({ scope: "all", asDefault })}>{t`All legs`}</button>
        </>
      }
    >
      <label className="flex items-center gap-2 text-[13px] text-zinc-700 dark:text-zinc-200 cursor-pointer">
        <Checkbox checked={asDefault} onChange={setAsDefault} label={t`Set as default for new videos`} />
        {t`Set as default for new videos`}
      </label>
    </Dialog>
  );
}
