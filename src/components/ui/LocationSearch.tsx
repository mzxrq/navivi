import { useState, useEffect } from "react";
import { Search, Loader2, MapPin, X } from "./icons";
import { useWorkspace } from "../../hooks/useWorkspace";
import { t } from "@lingui/core/macro";
import { useLingui } from "@lingui/react";
import { parseCoordinates } from "../../utils/coordinates";

interface SearchResult {
  place_id: number;
  display_name: string;
  lat: string;
  lon: string;
}

export function LocationSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [countryCode, setCountryCode] = useState<string>("");
  const { setWaypoints, setIsDirty } = useWorkspace();
  const { i18n } = useLingui();

  const currentLang = i18n.locale || "en";

  useEffect(() => {
    fetch("https://api.country.is/")
      .then((res) => res.json())
      .then((data) => {
        if (data.country) {
          setCountryCode(data.country.toLowerCase());
        }
      })
      .catch((err) => console.error("Could not determine IP country:", err));
  }, []);

  useEffect(() => {
    if (!query.trim()) {
      setResults([]);
      setIsOpen(false);
      setIsSearching(false);
      return;
    }

    // Nominatim would fuzzy-match "35.68, 139.76" to some named place, so a typed coordinate is offered as-is.
    const coords = parseCoordinates(query);
    if (coords) {
      const [lat, lng] = coords;
      setResults([{ place_id: -1, display_name: `${lat} ${lng}`, lat: String(lat), lon: String(lng) }]);
      setIsOpen(true);
      setIsSearching(false);
      return;
    }

    setIsSearching(true);
    const delayDebounceFn = setTimeout(async () => {
      try {
        let url = `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(
          query,
        )}&limit=5&accept-language=${currentLang}`;
        
        if (countryCode) {
          url += `&countrycodes=${countryCode}`;
        }

        const res = await fetch(url);
        if (!res.ok) throw new Error(t`no-internet`);

        const data = await res.json();
        setResults(data);
        setIsOpen(true);
      } catch (error) {
        console.error("Search failed:", error);
      } finally {
        setIsSearching(false);
      }
    }, 600);

    return () => clearTimeout(delayDebounceFn);
  }, [query, currentLang, countryCode]);

  const handleSelectPlace = (place: SearchResult) => {
    const lat = parseFloat(place.lat);
    const lng = parseFloat(place.lon);

    setWaypoints((prev) => [
      ...prev,
      {
        id: crypto.randomUUID(),
        lat,
        lng,
        name: place.display_name.split(",")[0],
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
              key={place.place_id}
              onClick={() => handleSelectPlace(place)}
              className="w-full text-left px-3 py-2.5 hover:bg-black/5 dark:hover:bg-white/5 transition-colors flex items-start gap-2 border-b border-zinc-100 dark:border-white/5 last:border-0 focus:outline-none focus:bg-black/5 dark:focus:bg-white/5"
            >
              <MapPin className="w-3.5 h-3.5 text-zinc-400 dark:text-zinc-500 shrink-0 mt-0.5" />
              <div className="flex flex-col min-w-0">
                <span className="text-xs font-bold text-zinc-900 dark:text-zinc-100 truncate">
                  {place.display_name.split(",")[0]}
                </span>
                <span className="text-[10px] text-zinc-500 dark:text-zinc-500 truncate">
                  {place.display_name.split(",").slice(1).join(",")}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
