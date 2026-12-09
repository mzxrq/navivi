import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Rnd } from "react-rnd";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Plus, Redo2, Trash2, Undo2 } from "../../components/ui/icons";
import { dialogButton } from "../../components/ui/Dialog";
import { Segmented } from "../../components/ui/Segmented";
import { Select } from "../../components/ui/Select";
import { callSidecar } from "../../services/sidecar";
import { useHistory } from "../../hooks/useHistory";
import { useWorkspace } from "../../hooks/useWorkspace";
import { readHud, writeHud } from "../../services/projectfs/hudJson";
import { BannerItemsEditor } from "./BannerItemsEditor";
import { Banner, BannerAnim, BannerOn, Box, Fit, Page, Section, SectionKind, SIDE_BY_SIDE, bannersFromHud, clampBox, hudWithBanners, newId, snapBox } from "./pageModel";

const W = 760;
const H = (W * 9) / 16;
const iconButton =
  "size-7 flex items-center justify-center rounded-lg text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-200 dark:hover:bg-white/5 disabled:opacity-30 disabled:pointer-events-none transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-navi";
const addButton =
  "h-8 w-full px-3 flex items-center gap-2 rounded-lg text-[13px] text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-40 disabled:pointer-events-none transition-colors";

const kindName = (k: SectionKind) => (k === "pic" ? t`Pictures` : t`Leg video`);

/** Moves and resizes the page's sections (the background) and banners (the HUD) over a 16:9 frame; saved sections go to the project's settings, banners to hud.json. */
export function PageLayoutEditor({ onClose }: { onClose: () => void }) {
  const { settings, updateSettings, metadata } = useWorkspace();
  const dir = metadata.directory_path;
  const page = useHistory<Page>({ sections: settings.layout?.sections ?? [], banners: [] });
  const [hud, setHud] = useState<Record<string, unknown> | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null); // the banner whose items are open
  const [styles, setStyles] = useState<string[]>(["default"]);
  const { state, set, reset } = page;

  useEffect(() => {
    let live = true;
    callSidecar<{ styles: string[] }>("card_styles", { card: "custom" }).then((r) => {
      if (live && r.success && r.styles.length) setStyles(r.styles);
    });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!dir) return;
    let live = true;
    readHud(dir).then((found) => {
      if (!live) return;
      setHud(found);
      reset({ sections: settings.layout?.sections ?? [], banners: found ? bannersFromHud(found) : [] });
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dir]);

  const everyId = [...state.sections.map((s) => s.id), ...state.banners.map((b) => b.id)];
  const section = state.sections.find((s) => s.id === selected);
  const banner = state.banners.find((b) => b.id === selected);

  const change = (id: string, patch: Partial<Section> & Partial<Banner>) =>
    set((p) => ({ sections: p.sections.map((s) => (s.id === id ? { ...s, ...patch } : s)), banners: p.banners.map((b) => (b.id === id ? { ...b, ...patch } : b)) }));
  const place = (id: string, box: Box, how: "move" | "resize") =>
    set((p) => {
      const others = [...p.sections, ...p.banners].filter((o) => o.id !== id);
      return {
        sections: p.sections.map((s) => (s.id === id ? { ...s, ...snapBox(box, others, how) } : s)),
        banners: p.banners.map((b) => (b.id === id ? { ...b, ...snapBox(box, others, how) } : b)),
      };
    });
  const addSection = (kind: SectionKind) => {
    const id = newId(kind === "pic" ? "pic" : "leg", everyId);
    set((p) => ({ ...p, sections: [...p.sections, { id, kind, ...clampBox({ x: 0.25, y: 0.25, w: 0.5, h: 0.5 }), z: p.sections.length, fit: "cover" }] }));
    setSelected(id);
  };
  const addBanner = () => {
    const id = newId("custom", everyId);
    set((p) => ({ ...p, banners: [...p.banners, { id, ...clampBox({ x: 0.03, y: 0.03, w: 0.36, h: 0.13 }), anim: "none", items: [] }] }));
    setSelected(id);
  };
  const remove = () => {
    if (!selected) return;
    set((p) => ({ sections: p.sections.filter((s) => s.id !== selected), banners: p.banners.filter((b) => b.id !== selected) }));
    setSelected(null);
  };

  const save = async () => {
    try {
      updateSettings({ layout: state.sections.length ? { sections: state.sections } : undefined });
      if (hud && dir) await writeHud(dir, hudWithBanners(hud, state.banners));
      onClose();
    } catch (e) {
      setError(String(e));
    }
  };

  // One listener for the editor's life, reading the latest state through a ref (several window handlers share Escape).
  const keys = useRef({ remove, undo: page.undo, redo: page.redo, onClose, editing });
  keys.current = { remove, undo: page.undo, redo: page.redo, onClose, editing };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keys.current.editing) return; // the items dialog has the keys
      if (e.key === "Escape") keys.current.onClose();
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); (e.shiftKey ? keys.current.redo : keys.current.undo)(); }
      else if (e.key === "Delete" && !(e.target instanceof HTMLInputElement)) keys.current.remove();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const box = (b: Box & { id: string }, tone: string, label: string, z: number, onOpen?: () => void) => (
    <Rnd
      key={b.id}
      bounds="parent"
      size={{ width: b.w * W, height: b.h * H }}
      position={{ x: b.x * W, y: b.y * H }}
      minWidth={0.02 * W}
      minHeight={0.02 * H}
      style={{ zIndex: z }}
      onMouseDown={() => setSelected(b.id)}
      onDragStop={(_e, d) => place(b.id, { ...b, x: d.x / W, y: d.y / H }, "move")}
      onResizeStop={(_e, _dir, ref, _delta, pos) => place(b.id, { x: pos.x / W, y: pos.y / H, w: ref.offsetWidth / W, h: ref.offsetHeight / H }, "resize")}
      className={`border-2 rounded-md flex items-center justify-center text-[12px] font-medium select-none ${tone} ${selected === b.id ? "ring-2 ring-navi" : ""}`}
    >
      <span onDoubleClick={onOpen} className="size-full flex items-center justify-center">{label}</span>
    </Rnd>
  );

  return createPortal(
    <div className="fixed inset-x-0 top-10 bottom-7 z-99999 flex bg-white dark:bg-zinc-900 animate-in fade-in duration-150">
      <div className="flex-1 flex items-center justify-center bg-zinc-100 dark:bg-zinc-950/60" onMouseDown={(e) => e.target === e.currentTarget && setSelected(null)}>
        <div className="relative bg-white dark:bg-zinc-800 shadow-lg overflow-hidden" style={{ width: W, height: H }} data-testid="page-frame">
          {state.sections.map((s) => box(s, s.kind === "pic" ? "border-sky-400 bg-sky-400/15 text-sky-700 dark:text-sky-300" : "border-emerald-400 bg-emerald-400/15 text-emerald-700 dark:text-emerald-300", kindName(s.kind), s.z))}
          {state.banners.map((b) => box(b, "border-navi bg-navi/20 text-navi", `${t`Banner`}${b.items.length ? ` (${b.items.length})` : ""}`, 1000, () => setEditing(b.id)))}
        </div>
      </div>
      <div className="w-64 shrink-0 border-l border-zinc-200 dark:border-white/10 p-3 flex flex-col gap-3 overflow-y-auto">
        <p className="text-[13px] font-semibold text-zinc-900 dark:text-zinc-100"><Trans>Page layout</Trans></p>
        <div>
          <p className="text-[11px] text-zinc-500 mb-1"><Trans>Add</Trans></p>
          <button type="button" className={addButton} disabled={state.sections.length > 0} onClick={() => { set((p) => ({ ...p, sections: SIDE_BY_SIDE })); setSelected(null); }}><Plus className="size-4" /><Trans>Pictures beside leg video</Trans></button>
          <button type="button" className={addButton} onClick={() => addSection("pic")}><Plus className="size-4" /><Trans>Pictures section</Trans></button>
          <button type="button" className={addButton} onClick={() => addSection("leg_video")}><Plus className="size-4" /><Trans>Leg video section</Trans></button>
          <button type="button" className={addButton} disabled={!hud} title={hud ? undefined : t`Banners need a themed look (a hud.json in the project folder).`} onClick={addBanner}><Plus className="size-4" /><Trans>Banner</Trans></button>
        </div>
        {section && (
          <div className="flex flex-col gap-2">
            <p className="text-[11px] text-zinc-500"><Trans>Section</Trans></p>
            <Segmented<SectionKind> compact value={section.kind} onChange={(kind) => change(section.id, { kind })} options={[{ id: "pic", label: t`Pictures` }, { id: "leg_video", label: t`Leg video` }]} />
            <p className="text-[11px] text-zinc-500"><Trans>When the shapes differ</Trans></p>
            <Segmented<Fit> compact value={section.fit ?? "cover"} onChange={(fit) => change(section.id, { fit })} options={[{ id: "cover", label: t`Crop` }, { id: "contain", label: t`Fit inside` }]} />
          </div>
        )}
        {banner && (
          <div className="flex flex-col gap-2">
            <p className="text-[11px] text-zinc-500"><Trans>Banner comes in</Trans></p>
            <Segmented<BannerAnim> compact value={banner.anim} onChange={(anim) => change(banner.id, { anim })} options={[{ id: "none", label: t`At once` }, { id: "fade", label: t`Fade` }, { id: "slide", label: t`Slide` }]} />
            <p className="text-[11px] text-zinc-500"><Trans>Shows on</Trans></p>
            <Select<BannerOn> label={t`Shows on`} value={banner.on ?? "legs"} onChange={(on) => change(banner.id, { on })} options={[{ value: "legs", label: t`Leg clips` }, { value: "stops", label: t`Stop clips` }, { value: "both", label: t`Leg and stop clips` }, { value: "overview", label: t`Course overview` }, { value: "ending", label: t`Ending` }, { value: "all", label: t`Every clip` }]} />
            {styles.length > 1 && (
              <>
                <p className="text-[11px] text-zinc-500"><Trans>Style</Trans></p>
                <Select<string> label={t`Style`} value={banner.style ?? "default"} onChange={(style) => change(banner.id, { style })} options={styles.map((s) => ({ value: s, label: s }))} />
              </>
            )}
            <button type="button" className={addButton} onClick={() => setEditing(banner.id)}><Trans>Edit items</Trans></button>
          </div>
        )}
        {selected && (
          <button type="button" className={addButton} onClick={remove}><Trash2 className="size-4" /><Trans>Delete</Trans></button>
        )}
        <div className="mt-auto flex flex-col gap-2">
          {error && <p className="text-[12px] text-red-500">{error}</p>}
          <div className="flex items-center gap-1">
            <button type="button" className={iconButton} title={t`Undo`} aria-label={t`Undo`} disabled={!page.canUndo} onClick={page.undo}><Undo2 className="size-4" /></button>
            <button type="button" className={iconButton} title={t`Redo`} aria-label={t`Redo`} disabled={!page.canRedo} onClick={page.redo}><Redo2 className="size-4" /></button>
            <span className="flex-1" />
            <button type="button" className={dialogButton.secondary} onClick={onClose}><Trans>Cancel</Trans></button>
            <button type="button" className={dialogButton.primary} onClick={save}><Trans>Save</Trans></button>
          </div>
        </div>
      </div>
      {editing && state.banners.find((b) => b.id === editing) && (
        <BannerItemsEditor
          banner={state.banners.find((b) => b.id === editing)!}
          onClose={() => setEditing(null)}
          onDone={(items) => { change(editing, { items }); setEditing(null); }}
        />
      )}
    </div>,
    document.body,
  );
}
