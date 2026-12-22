import { useState, useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { open } from "@tauri-apps/plugin-dialog";
import { useLingui } from "@lingui/react";
import Map from "react-map-gl/mapbox";
import { useWorkspace } from "../../hooks/useWorkspace";
import { useUI } from "../../hooks/useUI";
import { useAssistant } from "../../hooks/useAssistant";
import { Loader2, MapIcon, MapPin, Route, Search, X } from "../ui/icons";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Switch } from "./Switch";
import { DEFAULT_CHOICES, newProjectSettings, type NewProjectChoices } from "./newProjectSettings";
import { FACTORY_LOOK, newProjectLook, type CardLook, type CardLookName } from "../../features/editor/cardLook";
import { accentPill, focusRing, mutedText, panel, panelPill } from "../view/projects/styles";
import { setPendingImport, takeNewProjectStart } from "../../utils/pendingImport";
import { mapDefaults, mapStyles } from "../../config/constants";
import { findPlaces, type FoundPlace } from "../../services/geocode";
import { parseCoordinates } from "../../utils/coordinates";

type Origin = { name: string; coords: [number, number] };
type StartFrom = "blank" | "route";

const LAST_ORIGIN_KEY = "navivi_last_origin";

function initialOrigin(locale: string): Origin {
  try {
    const saved = JSON.parse(localStorage.getItem(LAST_ORIGIN_KEY) || "null");
    if (saved?.name && Array.isArray(saved.coords)) return saved;
  } catch {}
  return {
    name: locale === "ja" ? "大阪府大阪市" : "Osaka, Japan",
    coords: mapDefaults.startCoords,
  };
}

const fileName = (path: string) => path.split(/[\\/]/).pop() || path;

const input =
  "h-12 w-full rounded-full bg-tile px-4 text-sm text-zinc-900 outline-none placeholder:text-zinc-500 focus-visible:ring-2 focus-visible:ring-navi dark:text-zinc-100";

const LOOK_COLORS = { classic: "#64748b", dark: "#18181b", light: "#f4f4f5" } as const;

export function NewProject() {
  const { setCurrentView } = useUI();
  const { settings, updateMetadata, updateSettings, resetWorkspace } = useWorkspace();
  const { reset: resetAssistant } = useAssistant();
  const { i18n } = useLingui();

  const [projectName, setProjectName] = useState(t`Untitled Project`);
  const [startFrom, setStartFrom] = useState<StartFrom>("blank");
  const [routePath, setRoutePath] = useState<string | null>(null);

  const [origin, setOrigin] = useState<Origin>(() => initialOrigin(i18n.locale));
  const [originQuery, setOriginQuery] = useState(origin.name);
  const [searchResults, setSearchResults] = useState<FoundPlace[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchRef = useRef<HTMLDivElement>(null);

  const [choices, setChoices] = useState<Omit<NewProjectChoices, "cards">>(DEFAULT_CHOICES);
  const [cards, setCards] = useState<CardLook>(FACTORY_LOOK);
  const [introEnabled, setIntroEnabled] = useState(true);
  const [introTitle, setIntroTitle] = useState("");
  const [introSubtitle, setIntroSubtitle] = useState("");
  const pick = <K extends keyof typeof choices>(key: K) => (value: (typeof choices)[K]) =>
    setChoices((c) => ({ ...c, [key]: value }));

  const close = () => setCurrentView("title_screen");

  useEffect(() => {
    let live = true;
    void newProjectLook().then((look) => live && setCards(look));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setShowDropdown(false);
      }
    };
    window.addEventListener("mousedown", handleClickOutside);
    return () => window.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (showDropdown) setShowDropdown(false);
      else close();
    };
    window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [showDropdown]);

  useEffect(() => {
    if (!originQuery.trim() || originQuery === origin.name) {
      setSearchResults([]);
      setShowDropdown(false);
      setIsSearching(false);
      return;
    }

    const coords = parseCoordinates(originQuery);
    if (coords) {
      setSearchResults([{ name: `${coords[0]} ${coords[1]}`, region: "", lat: coords[0], lng: coords[1] }]);
      setShowDropdown(true);
      setIsSearching(false);
      return;
    }
    if (originQuery.trim().length < 2) {
      setSearchResults([]);
      setShowDropdown(false);
      setIsSearching(false);
      return;
    }

    setIsSearching(true);
    const abort = new AbortController();
    const timer = setTimeout(async () => {
      try {
        setSearchResults(await findPlaces(originQuery, { near: { lat: origin.coords[0], lng: origin.coords[1] }, language: i18n.locale, signal: abort.signal }));
        setShowDropdown(true);
        setIsSearching(false);
      } catch (error) {
        if ((error as Error).name === "AbortError") return;
        console.error("Search failed:", error);
        setIsSearching(false);
      }
    }, 600);

    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [originQuery, origin, i18n.locale]);

  const handleSelectPlace = (place: FoundPlace) => {
    setOrigin({ name: place.name, coords: [place.lat, place.lng] });
    setOriginQuery(place.name);
    setShowDropdown(false);
  };

  const pickRoute = async () => {
    const selected = await open({
      multiple: false,
      filters: [{ name: t`GPS/Text Files`, extensions: ["gpx", "fit", "tcx", "kml", "json", "txt", "md"] }],
    });
    if (typeof selected === "string") {
      setRoutePath(selected);
      setStartFrom("route");
    }
  };

  useEffect(() => {
    if (takeNewProjectStart() === "route") void pickRoute();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const missingFile = startFrom === "route" && !routePath;

  const handleCreate = () => {
    if (missingFile) return;
    const name = projectName.trim() || t`Untitled Project`;

    resetWorkspace();
    resetAssistant(); // a new project starts with a new conversation
    updateMetadata({
      project_name: name,
      project_id: "",
      status: "initialized",
      enable_intro: introEnabled,
      video_title: introTitle.trim(),
      video_subtitle: introSubtitle.trim(),
    });
    updateSettings({
      ...newProjectSettings,
      start_coords: origin.coords,
      fps: 30,
      ...newProjectSettings({ ...choices, cards }),
    });

    try {
      localStorage.setItem(LAST_ORIGIN_KEY, JSON.stringify(origin));
    } catch {}

    if (startFrom === "route" && routePath) setPendingImport({ kind: "route", path: routePath });
    else setPendingImport(null);

    setCurrentView("editor");
  };

  const sources: { id: StartFrom; icon: typeof MapIcon; label: string; detail: string; onPick?: () => void }[] = [
    { id: "blank", icon: MapIcon, label: t`Blank map`, detail: t`Add stops yourself` },
    {
      id: "route",
      icon: Route,
      label: t`GPS file`,
      detail: routePath ? fileName(routePath) : t`GPX, FIT, TCX or KML`,
      onPick: pickRoute,
    },
  ];

  const themed = choices.look !== "classic";
  const mapboxToken = settings?.mapbox_api_key || import.meta.env.VITE_MAPBOX_TOKEN;
  // Look only changes the cards, never the video's map, so the preview map stays light.
  const previewStyle = mapStyles.find((s) => s.id === "outdoors") ?? mapStyles[0];

  return createPortal(
    <div
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
      className="fixed inset-x-0 top-10 bottom-0 z-99999 flex items-center justify-center p-4 bg-zinc-950/30 backdrop-blur-[2px] animate-in fade-in duration-150 select-none"
    >
      <form
        role="dialog"
        aria-modal="true"
        aria-label={t`New project`}
        onSubmit={(e) => {
          e.preventDefault();
          handleCreate();
        }}
        className="grid h-215 max-h-full w-300 max-w-full grid-cols-[minmax(0,1fr)_400px] grid-rows-[48px_minmax(0,1fr)_48px] gap-3 rounded-[20px] bg-frame p-4 shadow-2xl animate-in zoom-in-95 duration-150"
      >
        <header className="col-span-2 flex items-center gap-2">
          <span className="size-2 rounded-full bg-navi" />
          <h2 className="flex-1 text-lg font-bold text-zinc-900 dark:text-zinc-100">
            <Trans>New project</Trans>
          </h2>
          <button type="button" onClick={close} aria-label={t`Close`} className={`${panelPill} size-10 bg-panel`}>
            <X className="size-4" />
          </button>
        </header>

        <div className={`${panel} gap-4 overflow-y-auto custom-scrollbar`}>
          <div className="grid shrink-0 grid-cols-2 gap-3">
            <Field label={t`Name`} htmlFor="new-project-name">
              <input
                id="new-project-name"
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                onFocus={(e) => e.currentTarget.select()}
                className={input}
                placeholder={t`project-name-placeholder`}
                autoFocus
              />
            </Field>
            <Field label={t`Starting point`} htmlFor="new-project-origin">
              <div ref={searchRef} className="relative">
                <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-zinc-500" />
                <input
                  id="new-project-origin"
                  type="text"
                  value={originQuery}
                  onChange={(e) => setOriginQuery(e.target.value)}
                  onFocus={() => searchResults.length > 0 && setShowDropdown(true)}
                  onKeyDown={(e) => {
                    if (e.key !== "Enter") return;
                    if (showDropdown && searchResults[0]) {
                      e.preventDefault();
                      handleSelectPlace(searchResults[0]);
                    } else if (isSearching || originQuery !== origin.name) e.preventDefault(); // not a chosen place yet: do not create the project
                  }}
                  placeholder={t`start-search-detail`}
                  className={`${input} pl-10 pr-11`}
                />
                <span className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center">
                  {isSearching ? (
                    <Loader2 className="mr-2 size-4 animate-spin text-navi" />
                  ) : (
                    originQuery && (
                      <button
                        type="button"
                        onClick={() => {
                          setOriginQuery("");
                          setSearchResults([]);
                        }}
                        aria-label={t`Clear`}
                        className={`flex size-8 items-center justify-center rounded-full text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100 ${focusRing}`}
                      >
                        <X className="size-3.5" />
                      </button>
                    )
                  )}
                </span>

                {showDropdown && searchResults.length > 0 && (
                  <div className="absolute inset-x-0 top-full z-50 mt-1.5 max-h-56 overflow-y-auto rounded-2xl bg-raised p-1 shadow-lg custom-scrollbar">
                    {searchResults.map((place) => (
                      <button
                        key={`${place.lat},${place.lng}`}
                        type="button"
                        onClick={() => handleSelectPlace(place)}
                        className="flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2 text-left hover:brightness-95"
                      >
                        <MapPin className="mt-0.5 size-4 shrink-0 text-zinc-500" />
                        <span className="min-w-0">
                          <span className="block truncate text-[13px] font-medium text-zinc-900 dark:text-zinc-100">
                            {place.name}
                          </span>
                          <span className={`block truncate text-[12px] ${mutedText}`}>
                            {place.region}
                          </span>
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </Field>
          </div>

          <Field label={t`Start from`}>
            <div className="grid grid-cols-2 gap-3">
              {sources.map((source) => {
                const selected = startFrom === source.id;
                return (
                  <button
                    key={source.id}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => (source.onPick ? source.onPick() : setStartFrom(source.id))}
                    className={`flex h-16 items-center gap-3 rounded-[14px] bg-tile px-4 text-left transition hover:brightness-95 dark:hover:brightness-110 ${focusRing} ${selected ? "ring-2 ring-navi" : ""}`}
                  >
                    <source.icon className={`size-5 shrink-0 ${selected ? "text-navi" : "text-zinc-500"}`} />
                    <span className="min-w-0">
                      <span className="block text-[15px] font-semibold text-zinc-900 dark:text-zinc-100">{source.label}</span>
                      <span className={`block truncate text-[13px] ${mutedText}`} title={source.detail}>
                        {source.detail}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          </Field>

          <Choice
            label={t`Travel between stops`}
            hint={t`Ferry and flying stay available per stop on the map`}
            value={choices.travel}
            onChange={pick("travel")}
            options={[
              { id: "walking", label: t`Walk` },
              { id: "driving", label: t`Drive` },
              { id: "per_stop", label: t`Set per stop` },
            ]}
          />
          <Choice
            label={t`Look`}
            hint={t`cards and colors`}
            value={choices.look}
            onChange={pick("look")}
            options={[
              { id: "classic", label: t`Classic`, swatch: LOOK_COLORS.classic },
              { id: "dark", label: t`Dark`, swatch: LOOK_COLORS.dark },
              { id: "light", label: t`Light`, swatch: LOOK_COLORS.light },
            ]}
          />
          {themed && (
            <Choice
              label={t`Card look`}
              value={cards.look}
              onChange={(look: CardLookName) => setCards((c) => ({ ...c, look }))}
              options={[
                { id: "solid", label: t`Solid` },
                { id: "glass", label: t`Glass` },
                { id: "minimal", label: t`Minimal` },
                { id: "bold", label: t({ message: "Bold", context: "card look" }) },
              ]}
            />
          )}
          <Choice
            label={t`Overview`}
            hint={t`how the video shows the whole route`}
            value={choices.overview}
            onChange={pick("overview")}
            options={[
              { id: "walk", label: t`Walk the route` },
              { id: "course", label: t`Whole route first` },
              { id: "map", label: t`Route map` },
            ]}
          />
          <Choice
            label={t`Opening`}
            hint={t`the intro before the walk`}
            value={choices.opening}
            onChange={pick("opening")}
            options={[
              { id: "slideshow", label: t`Slideshow` },
              { id: "cinematic", label: t`Cinematic` },
              { id: "documentary", label: t`Documentary` },
            ]}
          />
          <Choice
            label={t`Narration`}
            hint={t`language of the voice`}
            value={choices.narration}
            onChange={pick("narration")}
            options={[
              { id: "auto", label: t`Automatic` },
              { id: "ja", label: "日本語" },
              { id: "en", label: t`English` },
            ]}
          />

          <div className="rounded-[14px] bg-tile px-4 py-3">
            <label className="flex cursor-pointer items-center justify-between gap-6">
              <span className="min-w-0">
                <span className="block text-[15px] font-semibold text-zinc-900 dark:text-zinc-100">
                  <Trans>Title card</Trans>
                </span>
                <span className={`block text-[13px] ${mutedText}`}>
                  <Trans>Shows the title and subtitle at the start of the video</Trans>
                </span>
              </span>
              <Switch checked={introEnabled} onChange={setIntroEnabled} label={t`Title card`} />
            </label>
            {introEnabled && (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <input
                  type="text"
                  value={introTitle}
                  onChange={(e) => setIntroTitle(e.target.value)}
                  placeholder={projectName || t`Title`}
                  aria-label={t`Title`}
                  className={`${input} bg-panel`}
                />
                <input
                  type="text"
                  value={introSubtitle}
                  onChange={(e) => setIntroSubtitle(e.target.value)}
                  placeholder={t`Subtitle (optional)`}
                  aria-label={t`Subtitle`}
                  className={`${input} bg-panel`}
                />
              </div>
            )}
          </div>
        </div>

        <aside className={`${panel} relative overflow-hidden !p-0`} aria-label={t`Preview`}>
          <div className="absolute inset-0 bg-tile">
            {mapboxToken && (
              <Map
                longitude={origin.coords[1]}
                latitude={origin.coords[0]}
                zoom={11}
                interactive={false}
                attributionControl={false}
                mapStyle={previewStyle.url}
                mapboxAccessToken={mapboxToken}
              />
            )}
          </div>
          <span className="absolute left-1/2 top-1/2 size-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-navi shadow" />
          <span className="absolute left-3 top-3 rounded-full bg-panel px-3 py-1 text-[13px] font-semibold text-zinc-800 dark:text-zinc-100">
            <Trans>Preview</Trans>
          </span>
          {introEnabled && (
            <TitleCardPreview
              look={choices.look}
              cards={cards}
              title={introTitle.trim() || projectName.trim() || t`Untitled Project`}
              subtitle={introSubtitle.trim()}
            />
          )}
        </aside>

        <footer className="col-span-2 flex items-center gap-3">
          <p className={`flex-1 text-[13px] ${mutedText}`}>
            <Trans>You can change all of this later in Settings.</Trans>
          </p>
          <button type="button" onClick={close} className={`${panelPill} h-10 px-5 text-[13px]`}>
            <Trans>Cancel</Trans>
          </button>
          <button type="submit" disabled={missingFile} className={`${accentPill} h-10 px-5 text-[13px]`}>
            <Trans>Create project</Trans>
          </button>
        </footer>
      </form>
    </div>,
    document.body,
  );
}

/** A CSS approximation of the video's title card in the chosen look and card look. */
function TitleCardPreview({ look, cards, title, subtitle }: { look: NewProjectChoices["look"]; cards: CardLook; title: string; subtitle: string }) {
  const dark = look === "dark";
  const corners = cards.corners === "square" ? "rounded-none" : cards.corners === "pill" ? "rounded-[28px]" : "rounded-2xl";
  const base = look === "classic" ? "bg-slate-600 text-white" : dark ? "bg-zinc-900 text-white" : "bg-white text-zinc-900";
  const byLook: Record<CardLookName, string> = {
    solid: base,
    glass: `${dark || look === "classic" ? "bg-zinc-900/50 text-white" : "bg-white/50 text-zinc-900"} backdrop-blur-md`,
    minimal: `bg-transparent ${dark || look === "classic" ? "text-white" : "text-zinc-900"} [text-shadow:0_1px_6px_rgb(0_0_0/0.5)]`,
    bold: "bg-navi text-on-accent",
  };
  const shown = look === "classic" ? "solid" : cards.look;
  const custom = look !== "classic" && (cards.card || cards.text) && shown !== "minimal" ? { backgroundColor: cards.card, color: cards.text } : undefined;
  return (
    <div data-testid="title-card-preview" style={custom} className={`absolute inset-x-4 bottom-4 px-5 py-4 shadow-lg ${corners} ${byLook[shown]}`}>
      <div className={`truncate text-lg ${shown === "bold" ? "font-extrabold" : "font-semibold"}`}>{title}</div>
      {subtitle && <div className="truncate text-[13px] opacity-80">{subtitle}</div>}
    </div>
  );
}

function Field({ label, htmlFor, children }: { label: string; htmlFor?: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <label htmlFor={htmlFor} className="mb-1.5 block text-[13px] font-semibold text-zinc-900 dark:text-zinc-100">
        {label}
      </label>
      {children}
    </div>
  );
}

function Choice<T extends string>({
  label,
  hint,
  value,
  onChange,
  options,
}: {
  label: string;
  hint?: string;
  value: T;
  onChange: (value: T) => void;
  options: { id: T; label: string; swatch?: string }[];
}) {
  return (
    <div className="shrink-0">
      <div className="mb-1.5 flex items-baseline gap-2">
        <span className="text-[13px] font-semibold text-zinc-900 dark:text-zinc-100">{label}</span>
        {hint && <span className={`truncate text-[12px] ${mutedText}`}>{hint}</span>}
      </div>
      <div role="group" aria-label={label} className="flex gap-1 rounded-full bg-tile p-1">
        {options.map((o) => (
          <button
            key={o.id}
            type="button"
            aria-pressed={value === o.id}
            onClick={() => onChange(o.id)}
            className={`flex h-10 flex-1 items-center justify-center gap-2 rounded-full text-[13px] transition ${focusRing} ${
              value === o.id ? "bg-navi font-bold text-on-accent" : "font-semibold text-zinc-700 hover:text-zinc-900 dark:text-zinc-300 dark:hover:text-zinc-100"
            }`}
          >
            {o.swatch && <span className="size-3.5 rounded-full border border-black/20" style={{ backgroundColor: o.swatch }} />}
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}
