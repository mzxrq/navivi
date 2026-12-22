import { useState, useEffect } from "react";
import { Search, Loader2, MapPin, X } from "./icons";
import { useWorkspace } from "../../hooks/useWorkspace";
import { t } from "@lingui/core/macro";
import { useLingui } from "@lingui/react";
import { parseCoordinates } from "../../utils/coordinates";
import { findPlaces, type FoundPlace } from "../../services/geocode";

export function LocationSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<FoundPlace[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const { waypoints, settings, setWaypoints, setIsDirty } = useWorkspace();
  const { i18n } = useLingui();

  const currentLang = i18n.locale || "en";

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([]);
      setIsOpen(false);
      setIsSearching(false);
      return;
    }

    // Nominatim would fuzzy-match "35.68, 139.76" to some named place, so a typed coordinate is offered as-is.
    const coords = parseCoordinates(query);
    if (coords) {
      const [lat, lng] = coords;
      setResults([{ name: `${lat} ${lng}`, region: "", lat, lng }]);
      setIsOpen(true);
      setIsSearching(false);
      return;
    }

    setIsSearching(true);
    const abort = new AbortController();
    const last = waypoints[waypoints.length - 1];
    const start = settings?.start_coords;
    const near = last ? { lat: last.lat, lng: last.lng } : start ? { lat: start[0], lng: start[1] } : undefined;
    const delayDebounceFn = setTimeout(async () => {
      try {
        setResults(await findPlaces(query, { near, language: currentLang, signal: abort.signal }));
        setIsOpen(true);
      } catch (error) {
        if ((error as Error).name === "AbortError") return;
        console.error("Search failed:", error);
      }
      setIsSearching(false);
    }, 600);

    return () => {
      clearTimeout(delayDebounceFn);
      abort.abort();
    };
  }, [query, currentLang]); // eslint-disable-line react-hooks/exhaustive-deps -- the bias point is read when typing settles

  const handleSelectPlace = ({ lat, lng, name }: FoundPlace) => {

    setWaypoints((prev) => [
      ...prev,
      {
        id: crypto.randomUUID(),
        lat,
        lng,
        name,
        images: [],
        imagePans: [],
        narration: "",
        routeMode: "driving",
      },
    ]);

    if (setIsDirty) setIsDirty(true);

    setQuery("");
    setIsOpen(false);
    setResults([]);
  };

  return (
    <div className="relative shrink-0">
      <div className="relative">
        <div className="absolute inset-y-0 left-0 pl-2.5 flex items-center pointer-events-none">
          <Search className="h-3.5 w-3.5 text-zinc-400 dark:text-zinc-500" />
        </div>

        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t`search-location`}
          className="w-full h-8 bg-white dark:bg-white/4 border border-zinc-200 dark:border-white/8 focus:border-navi focus:ring-2 focus:ring-navi/20 text-[13px] rounded-lg pl-8 pr-8 text-zinc-900 dark:text-zinc-100 placeholder-zinc-400 dark:placeholder-zinc-500 focus:outline-none transition-colors"
        />

        <div className="absolute inset-y-0 right-0 pr-2 flex items-center">
          {isSearching ? (
            <Loader2 className="h-3.5 w-3.5 text-zinc-500 animate-spin" />
          ) : (
            query && (
              <button
                onClick={() => setQuery("")}
                className="p-1 hover:bg-black/5 dark:hover:bg-white/5 rounded-md text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-300 transition-colors"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )
          )}
        </div>
      </div>

      {isOpen && results.length > 0 && (
        <div className="absolute top-full left-0 right-0 mt-1.5 bg-white/95 dark:bg-[#09090b]/95 backdrop-blur-xl border border-zinc-200 dark:border-white/10 rounded-xl shadow-xl z-9999 max-h-56 overflow-y-auto custom-scrollbar animate-in fade-in zoom-in-95">
          {results.map((place) => (
            <button
              key={`${place.lat},${place.lng}`}
              onClick={() => handleSelectPlace(place)}
              className="w-full text-left px-3 py-2.5 hover:bg-black/5 dark:hover:bg-white/5 transition-colors flex items-start gap-2 border-b border-zinc-100 dark:border-white/5 last:border-0 focus:outline-none focus:bg-black/5 dark:focus:bg-white/5"
            >
              <MapPin className="w-3.5 h-3.5 text-zinc-400 dark:text-zinc-500 shrink-0 mt-0.5" />
              <div className="flex flex-col min-w-0">
                <span className="text-xs font-bold text-zinc-900 dark:text-zinc-100 truncate">
                  {place.name}
                </span>
                <span className="text-[10px] text-zinc-500 dark:text-zinc-500 truncate">
                  {place.region}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
