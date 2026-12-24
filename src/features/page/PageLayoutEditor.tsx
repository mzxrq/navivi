import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Rnd } from "react-rnd";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ArrowDown, ArrowUp, Copy, Film, ImageIcon, LayoutGrid, Plus, Redo2, Square, Trash2, Undo2 } from "../../components/ui/icons";
import { convertFileSrc } from "@tauri-apps/api/core";
import { Dialog, dialogButton } from "../../components/ui/Dialog";
import { Segmented } from "../../components/ui/Segmented";
import { Select } from "../../components/ui/Select";
import { Switch } from "../../components/ui/Switch";
import { open, save as saveDialog } from "@tauri-apps/plugin-dialog";
import { readTextFile, writeTextFile } from "@tauri-apps/plugin-fs";
import { callSidecar } from "../../services/sidecar";
import { useHistory } from "../../hooks/useHistory";
import { useWorkspace } from "../../hooks/useWorkspace";
import { BannerItemsEditor } from "./BannerItemsEditor";
import { CropDialog } from "./CropDialog";
import { PagePreview } from "./PagePreview";
import { forProject, LayoutTemplates, Template, useLayoutTemplates } from "./LayoutTemplates";
import { Tip } from "../../components/ui/Tip";
import { LayersList } from "./LayersList";
import { PositionFields } from "./PositionFields";
import { ShapeControls } from "./ShapeControls";
import { ShapeHandles } from "./ShapeHandles";
import { ShapeOutline } from "./ShapeOutline";
import { outline, Shape } from "./shapes";
import { FillControls, PaintControls } from "./PaintControls";
import { fillCss, Paint } from "./paint";
import { TEMPLATE_EXT, hiddenCards, hudWithHidden, pageFromTemplate, templateText, kindChoice, kindOptions, kindsOf, StopKind, Banner, BannerAnim, BannerOn, Box, Fit, builtinShown, LEG_CARDS, compassFromHud, ghostCardsFromHud, hudWithBuiltin, hudWithCompass, ON_OF_PAGE, PAGES, Page, PageId, Section, SectionKind, SectionPage, SIDE_BY_SIDE, bannersFromHud, clampBox, hudWithBanners, isShared, layoutFromPages, newId, onPage, pageBackgrounds, pageSections, snapBox, ARTBOARD, MAX_DECOR, decorDoc, reorder, copyPage, forKind } from "./pageModel";

const iconButton =
  "size-7 flex items-center justify-center rounded-lg text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 dark:hover:text-zinc-200 dark:hover:bg-white/5 disabled:opacity-30 disabled:pointer-events-none transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-navi";
const toolButton = `relative group/tool ${iconButton}`;
const group = "flex flex-col gap-2 p-3 border-b border-zinc-200 dark:border-white/10";
const caption = "text-[11px] text-zinc-500";
const outlined = "h-8 rounded-lg border border-zinc-200 dark:border-white/10 text-[13px] text-zinc-800 dark:text-zinc-100 hover:bg-zinc-100 dark:hover:bg-white/5";
const addButton =
  "min-h-8 w-full px-2 py-1 flex items-center gap-2 rounded-lg text-left text-[13px] text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-white/5 disabled:opacity-40 disabled:pointer-events-none transition-colors";

/** An "Add" row; a disabled one says why on hover (the span takes the hover, a disabled button gets none). */
function AddRow({ why, onClick, children }: { why?: string | null; onClick: () => void; children: React.ReactNode }) {
  return <span className="block" title={why ?? undefined}><button type="button" className={addButton} disabled={!!why} onClick={onClick}>{children}</button></span>;
}

const ARROWS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
const kindName = (k: SectionKind) => (k === "pic" ? t`Pictures` : t`Leg video`);
const pageName = (p: PageId) => ({ overview: t`Overview`, leg: t`Leg`, stop: t`Stop`, ending: t`Ending` })[p];

/** Moves and resizes the page's sections (the background) and banners (the HUD) over a 16:9 frame; saved sections go to the project's settings, banners to hud.json. */
export function PageLayoutEditor({ onClose }: { onClose: () => void }) {
  const { settings, updateSettings, metadata } = useWorkspace();
  const page = useHistory<Page>({ sections: pageSections(settings.layout), banners: [], compass: null });
  const [tab, setTab] = useState<PageId>("leg");
  const [view, setView] = useState<"boxes" | "preview">("boxes");
  const [stopKind, setStopKind] = useState<StopKind | "all">("all"); // legs and stops: one view per kind of stop
  const hud = settings.hud ?? null; // the project's themed look; banners are part of it
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null); // the banner whose items are open
  const [cropping, setCropping] = useState(false); // "choose crop area" is open
  const [confirming, setConfirming] = useState(false); // "discard your changes?" is open
  const [opened, setOpened] = useState<Page | null>(null);
  const [savedAs, setSavedAs] = useState<string | null>(null); // "save as new": outside history, so undo cannot point back at the original
  const [styles, setStyles] = useState<string[]>(["default"]);
  const [hidden, setHidden] = useState(() => new Set<string>()); // board aids only: not saved, the video is unchanged
  const [locked, setLocked] = useState(() => new Set<string>());
  const flip = (set: Set<string>, id: string) => new Set(set.has(id) ? [...set].filter((v) => v !== id) : [...set, id]);
  const [dragged, setDragged] = useState<Shape | null>(null); // the selected box's shape while a corner is dragged
  const { state, set, reset } = page;
  const [builtinChoice, setBuiltinChoice] = useState<boolean | null>(null); // the switch, once touched
  const showBuiltin = builtinChoice ?? (state.hidden ? !LEG_CARDS.every((n) => state.hidden!.includes(n)) : builtinShown(hud)); // the leg video's own cards
  const [W, setW] = useState(760); // the board grows with the window
  const H = (W * 9) / 16;
  const stage = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!stage.current || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(([{ contentRect: r }]) => setW(Math.round(Math.max(320, Math.min(1280, r.width - 48, ((r.height - 48) * 16) / 9)))));
    watch.observe(stage.current);
    return () => watch.disconnect();
  }, []);

  useEffect(() => {
    let live = true;
    callSidecar<{ styles: string[] }>("card_styles", { card: "custom" }).then((r) => {
      if (live && r.success && r.styles.length) setStyles(r.styles);
    });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    const first: Page = { sections: pageSections(settings.layout), banners: hud ? bannersFromHud(hud) : [], compass: hud ? compassFromHud(hud) : null, background: pageBackgrounds(settings.layout) };
    reset(first);
    setOpened({ ...first, hidden: hiddenCards(hud) });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Each tab is one page: its own sections (legs and stops only) and the banners that show on it.
  const sectionsHere: Section[] = tab === "leg" || tab === "stop" ? state.sections[tab] : [];
  const kindView = hud && (tab === "leg" || tab === "stop") ? stopKind : "all";
  const bannersHere = state.banners.filter((b) => onPage(b, tab) && forKind(b, kindView));
  const canSection = tab === "leg" || tab === "stop";
  const everyId = [...state.sections.leg.map((s) => s.id), ...state.sections.stop.map((s) => s.id), ...state.banners.map((b) => b.id)];
  const section = sectionsHere.find((s) => s.id === selected);
  const banner = bannersHere.find((b) => b.id === selected);

  const mapHere = (p: Page, f: (s: Section) => Section): Page => (canSection ? { ...p, sections: { ...p.sections, [tab]: p.sections[tab as SectionPage].map(f) } } : p);
  const change = (id: string, patch: Partial<Section> & Partial<Banner>) =>
    set((p) => ({ ...mapHere(p, (s) => (s.id === id ? { ...s, ...patch } : s)), banners: p.banners.map((b) => (b.id === id ? { ...b, ...patch } : b)) }));
  const place = (id: string, box: Box, how: "move" | "resize") =>
    set((p) => {
      const others = [...sectionsHere, ...bannersHere].filter((o) => o.id !== id);
      const moved = snapBox(box, others, how);
      return { ...mapHere(p, (s) => (s.id === id ? { ...s, ...moved } : s)), banners: p.banners.map((b) => (b.id === id ? { ...b, ...moved } : b)), compass: id === "compass" && p.compass ? { ...p.compass, x: moved.x, y: moved.y } : p.compass };
    });
  const setHere = (p: Page, sections: Section[]): Page => ({ ...p, sections: { ...p.sections, [tab as SectionPage]: sections } });
  const addSection = (kind: SectionKind) => {
    const id = newId(kind === "pic" ? "pic" : "leg", everyId);
    set((p) => setHere(p, [...sectionsHere, { id, kind, ...clampBox({ x: 0.25, y: 0.25, w: 0.5, h: 0.5 }), z: sectionsHere.length, fit: "cover" }]));
    setSelected(id);
  };
  const addBanner = () => {
    const id = newId("custom", everyId);
    set((p) => ({ ...p, banners: [...p.banners, { id, ...clampBox({ x: 0.03, y: 0.03, w: 0.36, h: 0.13 }), anim: "none", items: [], on: ON_OF_PAGE[tab], kinds: kindsOf(kindView) }] }));
    setSelected(id);
  };
  const remove = () => {
    if (!selected || locked.has(selected)) return;
    set((p) => ({ ...(canSection ? setHere(p, sectionsHere.filter((s) => s.id !== selected)) : p), banners: p.banners.filter((b) => b.id !== selected), compass: selected === "compass" ? null : p.compass }));
    setSelected(null);
  };

  const nudge = (dx: number, dy: number) => {
    const b = section ?? banner ?? (selected === "compass" && tab === "leg" ? state.compass : null);
    if (!b || locked.has(selected!) || hidden.has(selected!)) return false;
    const { x, y } = clampBox({ ...b, x: b.x + dx, y: b.y + dy }); // no snapping: it would swallow a 1% step
    if (section || banner) change(selected!, { x, y });
    else set((p) => ({ ...p, compass: { ...p.compass!, x, y } }));
    return true;
  };
  const duplicate = (b: Banner) => {
    const id = newId("custom", everyId);
    set((p) => ({ ...p, banners: [...p.banners, { ...b, ...clampBox({ ...b, x: b.x + 0.02, y: b.y + 0.02 }), id, ...(kindView === "all" ? {} : { kinds: [kindView] }) }] }));
    setSelected(id);
  };

  // typed or aligned positions are exact: no snapping
  const moveTo = (id: string, patch: Partial<Box>) => {
    const b = section ?? banner;
    if (b) change(id, clampBox({ ...b, ...patch }));
    else if (state.compass) set((p) => ({ ...p, compass: clampBox({ ...p.compass!, ...patch }) }));
  };
  const picked = section ?? banner ?? (selected === "compass" && tab === "leg" ? state.compass : null);
  const named = (name: string, id: string) => `${name} ${id.match(/\d+$/)?.[0] ?? ""}`.trim();
  const layers = [
    { id: "top", layers: tab === "leg" && state.compass ? [{ id: "compass", name: t`Compass`, fixed: true }] : [] },
    { id: "banners", layers: bannersHere.map((b) => ({ id: b.id, name: named(t`Banner`, b.id) })).reverse() },
    { id: "sections", layers: [...sectionsHere].sort((a, b) => a.z - b.z).reverse().map((s) => ({ id: s.id, name: named(kindName(s.kind), s.id) })) },
  ];
  const moveLayer = (id: string, by: number) => set((p) => {
    let next = p;
    for (let i = 0; i < Math.abs(by); i++) next = reorder(next, tab, id, by > 0 ? 1 : -1, kindView);
    return next;
  });

  const importDecor = async (id: string) => {
    try {
      const picked = await open({ filters: [{ name: "HTML", extensions: ["html", "htm"] }] });
      if (typeof picked !== "string") return;
      const html = await readTextFile(picked);
      if (html.length > MAX_DECOR) return setError(t`This HTML file is too big for a banner (100 KB at most).`);
      change(id, { decor: html });
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };
  const apply = (found: Page, template: string) => {
    set(() => ({ ...forProject(found, !!hud), template }));
    setBuiltinChoice(null);
    setSavedAs(null);
    setSelected(null);
    setError(null);
  };
  const pickTemplate = (picked: Template) => {
    const found = pageFromTemplate(picked.text);
    if (typeof found === "string") setError(found);
    else apply(found, picked.name);
  };
  const saveAsTemplate = async (name: string) => {
    try {
      await templates.write(name, current());
      setSavedAs(name);
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };
  const deleteTemplate = async (name: string) => {
    try {
      await templates.remove(name);
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };
  const importTemplate = async () => {
    try {
      const picked = await open({ filters: [{ name: t`Page layout`, extensions: ["json"] }] });
      if (typeof picked !== "string") return;
      const found = pageFromTemplate(await readTextFile(picked));
      if (typeof found === "string") return setError(found);
      const name = templates.free(picked.split(/[\\/]/).pop()!.replace(/(\.navilayout)?\.json$/i, ""));
      apply(found, name);
      await templates.write(name, found);
    } catch (e) {
      setError(String(e));
    }
  };
  const exportTemplate = async () => {
    try {
      const dest = await saveDialog({ defaultPath: `layout.${TEMPLATE_EXT}`, filters: [{ name: t`Page layout`, extensions: ["json"] }] });
      if (dest) await writeTextFile(dest, templateText(current()));
    } catch (e) {
      setError(String(e));
    }
  };

  // Unsaved work: any edit on the board (history is cleared on load) or the built-in switch.
  const dirty = page.canUndo || showBuiltin !== builtinShown(hud);
  const requestClose = () => (dirty ? setConfirming(true) : onClose());
  const thumb = metadata.thumbnail_path && /^([a-zA-Z]:[\/]|\/)/.test(metadata.thumbnail_path) ? convertFileSrc(metadata.thumbnail_path) : null;
  const ghosts = tab === "leg" && hud && showBuiltin && sectionsHere.length === 0 ? ghostCardsFromHud(hud) : []; // with sections the leg video carries no cards

  const compassChanged = JSON.stringify(state.compass) !== JSON.stringify(hud ? compassFromHud(hud) : null);
  // what Save writes, and what the preview draws before it
  const nextHud = () => {
    if (!hud) return null;
    const cards = state.hidden ? hudWithHidden(hud, state.hidden) : hud; // a picked template says which cards are off
    const chosen = builtinChoice === null ? cards : hudWithBuiltin(cards, builtinChoice);
    return hudWithBanners(compassChanged ? hudWithCompass(chosen, state.compass) : chosen, state.banners);
  };
  const current = (): Page => ({ ...state, hidden: hiddenCards(nextHud()) }); // the page as a template keeps it
  const templates = useLayoutTemplates(opened, !!hud);
  const linked = savedAs ?? state.template ?? templates.openedAs ?? "";
  const save = async () => {
    try {
      if (dirty && templates.own.some((o) => o.name === linked)) await templates.write(linked, current()); // their own: edits save over it
      const edited = nextHud();
      updateSettings({ layout: layoutFromPages(state.sections, state.background), ...(edited ? { hud: edited } : {}) });
      onClose();
    } catch (e) {
      setError(String(e));
    }
  };

  // One listener for the editor's life, reading the latest state through a ref (several window handlers share Escape).
  const keys = useRef({ nudge, remove, undo: page.undo, redo: page.redo, onClose: requestClose, editing, confirming: confirming || cropping });
  keys.current = { nudge, remove, undo: page.undo, redo: page.redo, onClose: requestClose, editing, confirming: confirming || cropping };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keys.current.editing || keys.current.confirming) return; // a dialog has the keys
      const arrow = ARROWS[e.key];
      if (arrow) {
        // not while typing, or when a corner handle or a list has taken the key
        if (e.defaultPrevented || (e.target as Element).closest?.("input, textarea, select, [role=listbox]")) return;
        const step = e.shiftKey ? 0.05 : 0.01;
        if (keys.current.nudge(arrow[0] * step, arrow[1] * step)) e.preventDefault();
      } else if (e.key === "Escape") keys.current.onClose();
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); (e.shiftKey ? keys.current.redo : keys.current.undo)(); }
      else if (e.key === "Delete" && !(e.target instanceof HTMLInputElement)) keys.current.remove();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const box = (b: Box & { id: string; shape?: Shape; paint?: Paint; decor?: string }, tone: string, label: string, z: number, onOpen?: () => void, fixed = false) => {
    const shape = (selected === b.id && dragged) || b.shape;
    const w = b.w * W, h = b.h * H;
    // a shaped box is drawn by its outline; the dashed rectangle only shows what is being moved and resized
    const drawn = !!(shape || b.paint || b.decor);
    const look = drawn
      ? `border border-dashed border-zinc-400/60 ${tone.split(" ").filter((c) => c.includes("text-")).join(" ")}`
      : `border-2 rounded-md ${tone} ${selected === b.id ? "ring-2 ring-navi" : ""}`;
    if (hidden.has(b.id)) return null;
    const held = locked.has(b.id);
    return (
      <Rnd
        key={b.id}
        bounds="parent"
        size={{ width: w, height: h }}
        position={{ x: b.x * W, y: b.y * H }}
        minWidth={0.02 * W}
        minHeight={0.02 * H}
        enableResizing={!fixed && !held}
        disableDragging={held}
        cancel=".shape-handle"
        style={{ zIndex: z, ...(held ? { pointerEvents: "none" } : {}) }} // locked: clicks reach what is under it
        onMouseDown={() => setSelected(b.id)}
        onDragStop={(_e, d) => {
          // a plain click must not snap; return nothing, as `false` keeps react-draggable dragging
          if (Math.abs(d.x - b.x * W) >= 1 || Math.abs(d.y - b.y * H) >= 1) place(b.id, { ...b, x: d.x / W, y: d.y / H }, "move");
        }}
        onResizeStop={(_e, _dir, ref, _delta, pos) => place(b.id, { x: pos.x / W, y: pos.y / H, w: ref.offsetWidth / W, h: ref.offsetHeight / H }, "resize")}
        className={`flex items-center justify-center text-[12px] font-medium select-none ${look}`}
      >
        {b.decor && (
          // the HTML is written in artboard px (600-high frame), so it is laid out at that size and scaled to the board
          <iframe title={label} sandbox="" scrolling="no" srcDoc={decorDoc(b.decor)} className="absolute left-0 top-0 border-0 pointer-events-none origin-top-left"
            style={{ width: b.w * ARTBOARD.w, height: b.h * ARTBOARD.h, transform: `scale(${H / ARTBOARD.h})`, clipPath: shape ? `polygon(${outline(shape, b.w * ARTBOARD.w, b.h * ARTBOARD.h).map(([x, y]) => `${x}px ${y}px`).join(",")})` : undefined }} />
        )}
        {drawn && <ShapeOutline shape={shape} paint={b.paint} w={w} h={h} scale={H / 1080} />}
        <span onDoubleClick={onOpen} className="relative size-full flex items-center justify-center" style={b.paint?.fill ? { textShadow: "0 0 3px #fff, 0 0 3px #fff" } : undefined}>{label}</span>
        {shape && selected === b.id && !held && <ShapeHandles shape={shape} w={w} h={h} onPreview={setDragged} onCommit={(s) => change(b.id, { shape: s })} />}
      </Rnd>
    );
  };

  const arrange = ([[1, t`Bring forward`, ArrowUp], [-1, t`Send back`, ArrowDown]] as const);

  return createPortal(
    <div className="fixed inset-x-0 top-9 bottom-10 short:top-0 short:bottom-7 short:pt-14 z-99999 flex flex-col bg-white dark:bg-zinc-900 animate-in fade-in duration-150">
      <header className="h-12 shrink-0 flex items-center gap-3 px-3 border-b border-zinc-200 dark:border-white/10">
        <p className="text-[13px] font-semibold text-zinc-900 dark:text-zinc-100 whitespace-nowrap"><Trans>Page layout</Trans></p>
        <Segmented<PageId> compact value={tab} onChange={(next) => { setTab(next); setSelected(null); }} options={PAGES.map((p) => ({ id: p, label: pageName(p) }))} />
        {hud && canSection && (
          <Segmented<StopKind | "all"> compact value={stopKind} onChange={(k) => { setStopKind(k); setSelected(null); }} options={[{ id: "all", label: t`All` }, { id: "normal", label: t`Normal` }, { id: "stopby", label: t`Stop-by` }, { id: "closed", label: t`Closed` }]} />
        )}
        <span className="flex-1" />
        {error && <p role="alert" className="min-w-0 truncate text-[12px] text-red-500" title={error}>{error}</p>}
        <Segmented<"boxes" | "preview"> compact value={view} onChange={setView} options={[{ id: "boxes", label: t`Boxes` }, { id: "preview", label: t`Preview` }]} />
        <div className="flex">
          <button type="button" className={iconButton} title={t`Undo`} aria-label={t`Undo`} disabled={!page.canUndo} onClick={page.undo}><Undo2 className="size-4" /></button>
          <button type="button" className={iconButton} title={t`Redo`} aria-label={t`Redo`} disabled={!page.canRedo} onClick={page.redo}><Redo2 className="size-4" /></button>
        </div>
        <button type="button" className={dialogButton.secondary} onClick={requestClose}><Trans>Cancel</Trans></button>
        <button type="button" className={dialogButton.primary} onClick={save}><Trans>Save</Trans></button>
      </header>
      <div className="flex-1 min-h-0 flex">
        <aside className="w-56 shrink-0 flex flex-col overflow-y-auto border-r border-zinc-200 dark:border-white/10">
          <div className={group}>
            <p className={caption}><Trans>Add</Trans></p>
            <div>
              <AddRow why={canSection ? null : t`The overview and ending take banners only.`} onClick={() => addSection("pic")}><ImageIcon className="size-4 text-zinc-400" /><Trans>Pictures section</Trans></AddRow>
              <AddRow why={canSection ? null : t`The overview and ending take banners only.`} onClick={() => addSection("leg_video")}><Film className="size-4 text-zinc-400" /><Trans>Leg video section</Trans></AddRow>
              <AddRow why={hud ? null : t`This project uses the classic look, so it has no banners.`} onClick={addBanner}><Square className="size-4 text-zinc-400" /><Trans>Banner</Trans></AddRow>
              <AddRow why={!hud ? t`This project uses the classic look, so it has no compass card.` : tab !== "leg" ? t`The compass belongs to the leg page.` : state.compass ? t`The compass is already on this page.` : null} onClick={() => { set((p) => ({ ...p, compass: compassFromHud(null) })); setSelected("compass"); }}><Plus className="size-4 text-zinc-400" /><Trans>Compass</Trans></AddRow>
              <AddRow why={!canSection ? t`The overview and ending take banners only.` : sectionsHere.length > 0 ? t`This page already has sections. Delete them to start from this layout.` : null} onClick={() => { set((p) => setHere(p, SIDE_BY_SIDE)); setSelected(null); }}><LayoutGrid className="size-4 text-zinc-400" /><Trans>Pictures beside leg video</Trans></AddRow>
            </div>
          </div>
          <div className="p-3">
            <LayersList groups={layers} selected={selected} hidden={hidden} locked={locked} onSelect={setSelected}
              onHide={(id) => setHidden((v) => flip(v, id))} onLock={(id) => setLocked((v) => flip(v, id))} onMove={moveLayer} />
          </div>
          <div className="mt-auto p-3 border-t border-zinc-200 dark:border-white/10">
            {canSection && (sectionsHere.length > 0 || bannersHere.some((b) => (b.on ?? "legs") === ON_OF_PAGE[tab])) && (
              <button type="button" className={addButton} onClick={() => set((p) => copyPage(p, tab as SectionPage))}>
                {tab === "leg" ? <Trans>Copy to Stop page</Trans> : <Trans>Copy to Leg page</Trans>}
              </button>
            )}
            <LayoutTemplates templates={templates} value={linked} onPick={pickTemplate} onSaveNew={saveAsTemplate} onDelete={deleteTemplate} />
            <button type="button" className={addButton} onClick={importTemplate}><Trans>Import layout file…</Trans></button>
            <button type="button" className={addButton} onClick={exportTemplate}><Trans>Export layout file…</Trans></button>
          </div>
        </aside>
        <main ref={stage} className="flex-1 min-w-0 flex items-center justify-center overflow-hidden bg-zinc-100 dark:bg-zinc-950/60" onMouseDown={(e) => e.target === e.currentTarget && setSelected(null)}>
        {view === "preview" && (metadata.directory_path
          ? <PagePreview dir={metadata.directory_path} page={tab} layout={layoutFromPages(state.sections, state.background) ?? {}} hud={nextHud()} kind={kindView === "all" ? "normal" : kindView} w={W} h={H} />
          : <p className="text-[12px] text-zinc-500"><Trans>Save the project first to preview it.</Trans></p>)}
        {view === "boxes" && (
        <div className="relative bg-white dark:bg-zinc-800 shadow-lg overflow-hidden" style={{ width: W, height: H }} data-testid="page-frame">
          {canSection && sectionsHere.length > 0 && state.background?.[tab as SectionPage] && <div className="absolute inset-0 pointer-events-none" style={{ background: fillCss(state.background[tab as SectionPage]!) }} />}
          {thumb && <img src={thumb} alt="" draggable={false} className="absolute inset-0 size-full object-cover opacity-40 pointer-events-none" onError={(e) => { e.currentTarget.style.display = "none"; }} />}
          <span className="absolute left-3 bottom-2 px-1.5 py-0.5 rounded bg-white/80 dark:bg-zinc-900/70 text-[11px] text-zinc-500 pointer-events-none select-none"><Trans>The video area. Boxes show where things go.</Trans></span>
          {ghosts.map((g) => (
            <div key={g.id} className="absolute rounded-md border border-dashed border-zinc-400/70 bg-white/40 dark:bg-white/5 flex items-center justify-center text-[11px] text-zinc-500 pointer-events-none select-none" style={{ left: g.x * W, top: g.y * H, width: g.w * W, height: g.h * H }}>
              {g.id === "next" ? t`Next stop` : g.id === "remaining" ? t`Distance left` : t`This leg`}
            </div>
          ))}
          {sectionsHere.map((s) => box(s, s.kind === "pic" ? "border-sky-400 bg-sky-400/15 text-sky-700 dark:text-sky-300" : "border-emerald-400 bg-emerald-400/15 text-emerald-700 dark:text-emerald-300", kindName(s.kind), s.z))}
          {tab === "leg" && state.compass && box({ ...state.compass, id: "compass" }, "border-amber-400 bg-amber-400/15 text-amber-700 dark:text-amber-300", t`Compass`, 1000, undefined, true)}
          {bannersHere.map((b) => box(b, "border-navi bg-navi/20 text-navi", `${t`Banner`}${b.items.length ? ` (${b.items.length})` : ""}`, 1000, () => setEditing(b.id)))}
        </div>
        )}
        </main>
        <aside className="w-64 shrink-0 flex flex-col overflow-y-auto border-l border-zinc-200 dark:border-white/10">
          {picked && (
            <>
              <div className="flex items-center gap-0.5 h-11 shrink-0 px-3 border-b border-zinc-200 dark:border-white/10">
                <p className="flex-1 min-w-0 truncate text-[13px] font-medium text-zinc-900 dark:text-zinc-100">{layers.flatMap((g) => g.layers).find((l) => l.id === selected)?.name}</p>
                {(section || banner) && arrange.map(([by, label, Icon]) => (
                  <button key={by} type="button" className={toolButton} aria-label={label} disabled={reorder(state, tab, selected!, by, kindView) === state} onClick={() => set((p) => reorder(p, tab, selected!, by, kindView))}><Icon className="size-4" /><Tip label={label} /></button>
                ))}
                {banner && <button type="button" className={toolButton} aria-label={t`Duplicate banner`} onClick={() => duplicate(banner)}><Copy className="size-4" /><Tip label={t`Duplicate banner`} /></button>}
                <button type="button" className={toolButton} aria-label={t`Delete`} disabled={locked.has(selected!)} onClick={remove}><Trash2 className="size-4" /><Tip label={t`Delete`} align="end" /></button>
              </div>
              <div className={group}><PositionFields key={selected} box={picked} sized={selected !== "compass"} disabled={locked.has(selected!)} onChange={(patch) => moveTo(selected!, patch)} /></div>
            </>
          )}
          {section && (
            <div className={group}>
              <p className={caption}><Trans>Section</Trans></p>
              <Segmented<SectionKind> compact value={section.kind} onChange={(kind) => change(section.id, { kind })} options={[{ id: "pic", label: t`Pictures` }, { id: "leg_video", label: t`Leg video` }]} />
              <p className={caption}><Trans>When the shapes differ</Trans></p>
              <Segmented<Fit> compact value={section.fit ?? "cover"} onChange={(fit) => change(section.id, { fit })} options={[{ id: "cover", label: t`Crop` }, { id: "contain", label: t`Fit inside` }]} />
              {(section.fit ?? "cover") === "cover" && <button type="button" className={outlined} onClick={() => setCropping(true)}><Trans>Choose crop area…</Trans></button>}
            </div>
          )}
          {banner && (
            <div className={group}>
              <button type="button" className={outlined} onClick={() => setEditing(banner.id)}><Trans>Edit items</Trans></button>
              {isShared(banner) && <p className={caption}><Trans>Shown on several pages: moving it moves it everywhere.</Trans></p>}
              <p className={caption}><Trans>Banner comes in</Trans></p>
              <Segmented<BannerAnim> compact value={banner.anim} onChange={(anim) => change(banner.id, { anim })} options={[{ id: "none", label: t`At once` }, { id: "fade", label: t`Fade` }, { id: "slide", label: t`Slide` }]} />
              <p className={caption}><Trans>Shows on</Trans></p>
              <Select<BannerOn> label={t`Shows on`} value={banner.on ?? "legs"} onChange={(on) => change(banner.id, { on })} options={[{ value: "legs", label: t`Leg clips` }, { value: "stops", label: t`Stop clips` }, { value: "both", label: t`Leg and stop clips` }, { value: "overview", label: t`Course overview` }, { value: "ending", label: t`Ending` }, { value: "all", label: t`Every clip` }]} />
              <p className={caption}><Trans>Shows for</Trans></p>
              <Select<StopKind | "all"> label={t`Shows for`} value={kindChoice(banner.kinds)} onChange={(k) => { change(banner.id, { kinds: kindsOf(k) }); if (kindView !== "all" && k !== "all") setStopKind(k); }} options={kindOptions()} />
              {styles.length > 1 && (
                <>
                  <p className={caption}><Trans>Style</Trans></p>
                  <Select<string> label={t`Style`} value={banner.style ?? "default"} onChange={(style) => change(banner.id, { style })} options={styles.map((v) => ({ value: v, label: v }))} />
                </>
              )}
            </div>
          )}
          {(section || banner) && <div className={group}><ShapeControls shape={(section ?? banner)!.shape} onChange={(shape) => change(selected!, { shape })} /></div>}
          {(section || banner) && <div className={group}><PaintControls kind={section ? "section" : "banner"} paint={(section ?? banner)!.paint} onChange={(paint) => change(selected!, { paint })} /></div>}
          {banner && (
            <div className={group}>
              <button type="button" className={addButton} onClick={() => importDecor(banner.id)}><Trans>Import HTML decoration…</Trans></button>
              {banner.decor && <button type="button" className={addButton} onClick={() => change(banner.id, { decor: undefined })}><Trans>Remove HTML decoration</Trans></button>}
            </div>
          )}
          {!picked && (
            <>
              <p className="p-3 text-[12px] text-zinc-500 border-b border-zinc-200 dark:border-white/10"><Trans>Select something on the page, or add it from the left.</Trans></p>
              {tab === "leg" && hud && sectionsHere.length === 0 && ( // with sections the leg video carries no cards at all
                <div className="flex items-start justify-between gap-2 p-3 border-b border-zinc-200 dark:border-white/10">
                  <p className="text-[12px] text-zinc-800 dark:text-zinc-200"><Trans>Built-in leg cards</Trans><span className="block text-[11px] text-zinc-500"><Trans>Next stop, distance left and leg distance. Off: only your banners and the compass show.</Trans></span></p>
                  <Switch checked={showBuiltin} onChange={setBuiltinChoice} label={t`Built-in leg cards`} />
                </div>
              )}
            </>
          )}
          {canSection && sectionsHere.length > 0 && (!picked || section) && (
            <div className={group}><FillControls label={t`Page background`} fallback="#000000" fill={state.background?.[tab as SectionPage]} onChange={(fill) => set((p) => ({ ...p, background: { ...p.background, [tab]: fill } }))} /></div>
          )}
        </aside>
      </div>
      {cropping && section && (
        <CropDialog dir={metadata.directory_path} page={tab} section={section} onClose={() => setCropping(false)} onDone={(crop) => { change(section.id, { crop }); setCropping(false); }} />
      )}
      {confirming && (
        <Dialog
          title={t`Discard your changes?`}
          subtitle={t`The page layout has edits that are not saved yet.`}
          onClose={() => setConfirming(false)}
          footer={<>
            <button type="button" className={dialogButton.secondary} onClick={() => setConfirming(false)}><Trans>Keep editing</Trans></button>
            <button type="button" className={dialogButton.danger} onClick={onClose}><Trans>Discard</Trans></button>
          </>}
        />
      )}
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
