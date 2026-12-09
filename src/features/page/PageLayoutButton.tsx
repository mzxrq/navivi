import { useState } from "react";
import { Trans } from "@lingui/react/macro";
import { dialogButton } from "../../components/ui/Dialog";
import { PageLayoutEditor } from "./PageLayoutEditor";

/** The row in Project settings that opens the page layout editor. */
export function PageLayoutButton() {
  const [open, setOpen] = useState(false);
  return (
    <div className="pt-4 border-t border-zinc-100 dark:border-white/5 flex items-center justify-between gap-3">
      <div>
        <p className="text-[13px] font-medium text-zinc-900 dark:text-zinc-100"><Trans>Page layout</Trans></p>
        <p className="mt-0.5 text-[12px] text-zinc-500 dark:text-zinc-400"><Trans>Put the pictures beside the leg video, and place banners over them.</Trans></p>
      </div>
      <button type="button" className={dialogButton.secondary} onClick={() => setOpen(true)}><Trans>Edit</Trans></button>
      {open && <PageLayoutEditor onClose={() => setOpen(false)} />}
    </div>
  );
}
