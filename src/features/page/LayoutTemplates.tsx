import { useEffect, useMemo, useState } from "react";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ComboBox } from "../../components/ui/ComboBox";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { Trash2 } from "../../components/ui/icons";
import { Tip } from "../../components/ui/Tip";
import { useAddons } from "../../hooks/useAddons";
import { db } from "../../services/db";
import { Page, pageFromTemplate, templateText } from "./pageModel";

const KEY = "page_layout_templates"; // app-wide, like the custom banner themes
export interface Template { name: string; text: string }

/** A classic project has no banners, compass or cards: a template only gives it sections. */
export const forProject = (page: Page, themed: boolean): Page => (themed ? page : { ...page, banners: [], compass: null, hidden: undefined });

/** The theme add-ons' layouts and the user's own. `opened` is the page as the editor opened it. */
export function useLayoutTemplates(opened: Page | null, themed: boolean) {
  const [own, setOwn] = useState<Template[]>([]);
  const addons = useAddons("theme");
  const themes = addons.flatMap((a) => (a.layout ? [{ name: a.name, text: a.layout }] : []));
  useEffect(() => {
    db.appSettings.get<Template[]>(KEY).then((v) => { if (Array.isArray(v)) setOwn(v); }).catch(() => {});
  }, []);

  // The one of the user's own that the project already looks like, so editing it saves over it.
  const openedAs = useMemo(() => {
    if (!opened) return undefined;
    const same = (page: Page) => templateText(forProject(page, themed));
    const now = same(opened);
    return own.find((o) => { const page = pageFromTemplate(o.text); return typeof page !== "string" && same(page) === now; })?.name;
  }, [own, opened, themed]);

  /** Adds or replaces `name`. A classic project's page keeps the banners the template already had. */
  const write = async (name: string, page: Page) => {
    const was = own.find((o) => o.name === name);
    const old = was && !themed ? pageFromTemplate(was.text) : null;
    const full = old && typeof old !== "string" ? { ...page, banners: old.banners, compass: old.compass, hidden: old.hidden } : page;
    const entry = { name, text: templateText(full) };
    const all = was ? own.map((o) => (o.name === name ? entry : o)) : [...own, entry];
    await db.appSettings.set(KEY, all);
    setOwn(all);
  };
  const remove = async (name: string) => {
    const all = own.filter((o) => o.name !== name);
    await db.appSettings.set(KEY, all);
    setOwn(all);
  };
  const taken = (name: string) => themes.some((o) => o.name === name) || own.some((o) => o.name === name);
  const free = (base: string) => { let name = base; for (let n = 2; taken(name); n++) name = `${base} (${n})`; return name; };
  return { own, themes, openedAs, write, remove, free };
}

interface Props {
  templates: ReturnType<typeof useLayoutTemplates>;
  value: string;
  onPick: (template: Template) => void;
  onSaveNew: (name: string) => void;
  onDelete: (name: string) => void;
}

export function LayoutTemplates({ templates: { own, themes }, value, onPick, onSaveNew, onDelete }: Props) {
  const [name, setName] = useState("");
  const [replacing, setReplacing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const typed = name.trim();
  const isTheme = themes.some((o) => o.name === typed);
  const saveNew = () => {
    if (!typed || isTheme) return;
    if (own.some((o) => o.name === typed)) return setReplacing(true);
    onSaveNew(typed);
    setName("");
  };
  const all = [...themes, ...own];
  const shown = all.some((o) => o.name === value) ? value : ""; // a deleted one is no longer named
  const mine = own.some((o) => o.name === shown); // a theme's layout goes with its add-on
  return (
    <div className="flex flex-col gap-2 pb-2">
      <p className="text-[11px] text-zinc-500"><Trans>Layout template</Trans></p>
      <div className="flex gap-1">
        <ComboBox className="min-w-0 flex-1" label={t`Layout template`} value={shown} options={all.map((o) => o.name)}
          groupOf={(n) => (own.some((o) => o.name === n) ? t`Yours` : t`From themes`)}
          onChange={(n) => { const found = all.find((o) => o.name === n); if (found) onPick(found); }} />
        <button type="button" className="relative group/tool size-8 shrink-0 flex items-center justify-center rounded-lg text-zinc-500 hover:text-red-500 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-30 disabled:pointer-events-none" aria-label={t`Delete layout template`} disabled={!mine} onClick={() => setDeleting(true)}>
          <Trash2 className="size-4" /><Tip label={t`Delete layout template`} align="end" />
        </button>
      </div>
      <div className="flex gap-1">
        <input className="h-8 min-w-0 flex-1 px-2 rounded-lg bg-white dark:bg-zinc-950/40 border border-zinc-200 dark:border-white/10 text-[13px] text-zinc-900 dark:text-zinc-100 outline-none focus:border-navi"
          value={name} maxLength={40} aria-label={t`New template name`} placeholder={t`New name`}
          onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && saveNew()} />
        <button type="button" className="h-8 px-2 rounded-lg border border-zinc-200 dark:border-white/10 text-[13px] text-zinc-800 dark:text-zinc-100 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-40" disabled={!typed || isTheme} onClick={saveNew}><Trans>Save as new</Trans></button>
      </div>
      {isTheme && <p className="text-[11px] text-red-500"><Trans>A theme already uses this name.</Trans></p>}
      {replacing && (
        <Dialog title={t`Replace this template?`} subtitle={t`You already have a template with this name.`} onClose={() => setReplacing(false)}
          footer={<>
            <button type="button" className={dialogButton.secondary} onClick={() => setReplacing(false)}><Trans>Keep it</Trans></button>
            <button type="button" className={dialogButton.danger} onClick={() => { setReplacing(false); onSaveNew(typed); setName(""); }}><Trans>Replace</Trans></button>
          </>}
        />
      )}
      {deleting && (
        <Dialog title={t`Delete this template?`} subtitle={t`Projects that use this layout keep it.`} onClose={() => setDeleting(false)}
          footer={<>
            <button type="button" className={dialogButton.secondary} onClick={() => setDeleting(false)}><Trans>Keep it</Trans></button>
            <button type="button" className={dialogButton.danger} onClick={() => { setDeleting(false); onDelete(shown); }}><Trans>Delete</Trans></button>
          </>}
        />
      )}
    </div>
  );
}
