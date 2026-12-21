import { afterEach, describe, expect, it, vi } from "vitest";
import { boundsAround, distanceKm, findPlaces, geocodePlace, relaxedQueries, geocodeRoute, geocodeUrl, GeoPoint, Lookup, geocodeSettings, nameVariants, regionHintOf, regionOf, spikes, stripRegion } from "../../src/services/geocode";

const WAKAYAMA: GeoPoint = { lat: 34.0, lng: 135.19, country: "jp" };

describe("regionOf / stripRegion", () => {
  it("finds the area most names end with", () => {
    const places = ["Sainen-ji Temple, Wakayama", "Mt. Kabuto, Wakayama", "Kyoshi Sta., Osaka"];
    expect(regionOf(places)).toBe("Wakayama");
    expect(stripRegion(places[0], "Wakayama")).toBe("Sainen-ji Temple");
    expect(stripRegion(places[2], "Wakayama")).toBe("Kyoshi Sta., Osaka");
  });
  it("keeps the prefecture with the country instead of the country alone", () => {
    const places = ["Sainen-ji, Wakayama, Japan", "Mt. Kabuto, Wakayama, Japan", "Hongu, Wakayama, Japan"];
    expect(regionOf(places)).toBe("Wakayama, Japan");
    expect(stripRegion(places[0], "Wakayama, Japan")).toBe("Sainen-ji");
    expect(regionOf(["A, Tokyo, Japan", "B, Kyoto, Japan"])).toBe("Japan");
  });
  it("finds none when names carry no shared area", () => {    expect(regionOf(["Hongu", "Nachi"])).toBeNull();
    expect(regionOf(["A, X", "B, Y", "C, Z"])).toBeNull();
    expect(regionOf(["Only, Here"])).toBe("Here");
  });
});

describe("geocodeUrl limits", () => {
  const bounds = boundsAround(WAKAYAMA, 0.8);
  it("restricts Mapbox to a country and a box", () => {
    const url = geocodeUrl("Sainen-ji", { mapboxToken: "tk", country: "jp", bounds });
    expect(url).toContain("&country=jp");
    expect(url).toContain("&bbox=134.39,33.2,135.99,34.8");
  });
  it("asks Nominatim for a few matches when it knows where the route is, so the closest can be chosen", () => {
    expect(geocodeUrl("甲山", { near: WAKAYAMA })).toContain("limit=5");
    expect(geocodeUrl("甲山", {})).toContain("limit=1");
  });
  it("makes the Nominatim box a hard limit", () => {
    const url = geocodeUrl("Sainen-ji", { country: "jp", bounds });
    expect(url).toContain("bounded=1");
    expect(url).toContain("countrycodes=jp");
  });
});

describe("geocodePlace", () => {
  it("takes the namesake closest to the route, not the first one OpenStreetMap lists", async () => {
    const hits = [
      { lat: "35.6964", lon: "138.6286" },
      { lat: "34.2322", lon: "135.1916" },
    ];
    vi.stubGlobal("fetch", async () => ({ json: async () => hits }));
    try {
      const point = await geocodePlace("甲山", { near: WAKAYAMA });
      expect(point).toMatchObject({ lat: 34.2322, lng: 135.1916 });
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("distanceKm", () => {
  it("is about 111 km per degree of latitude", () => {
    expect(distanceKm({ lat: 34, lng: 135 }, { lat: 35, lng: 135 })).toBeCloseTo(111.2, 0);
  });
});

// A lookup that knows a few places and honors the box, like the real services do.
const world: Record<string, GeoPoint> = {
  Wakayama: WAKAYAMA,
  "Sainen-ji": { lat: 34.2547, lng: 135.1485 },
  "Mt. Kabuto": { lat: 34.27, lng: 135.2 },
};
const fakeLookup: Lookup = async (place, c) => {
  const hit = world[place];
  if (!hit) return null;
  if (c.bounds && (hit.lng < c.bounds.west || hit.lng > c.bounds.east || hit.lat < c.bounds.south || hit.lat > c.bounds.north)) return null;
  return hit;
};

describe("geocodeRoute", () => {
  it("resolves small places inside the region and puts an unknown one between its neighbors, marked uncertain", async () => {
    const places = ["Sainen-ji, Wakayama", "Nowhere, Wakayama", "Mt. Kabuto, Wakayama"];
    const out = await geocodeRoute(places, { lookup: fakeLookup });
    expect(out.failed).toEqual([]);
    expect(out.found.map((f) => [f.name, f.uncertain])).toEqual([
      ["Sainen-ji, Wakayama", false],
      ["Nowhere, Wakayama", true],
      ["Mt. Kabuto, Wakayama", false],
    ]);
    const middle = out.found[1].point;
    expect(middle.lat).toBeCloseTo((34.2547 + 34.27) / 2, 4);
    expect(middle.lng).toBeCloseTo((135.1485 + 135.2) / 2, 4);
  });

  it("fails every place when nothing could be located at all", async () => {
    const out = await geocodeRoute(["Nowhere, X", "Nothing, X"], { lookup: async () => null });
    expect(out.found).toEqual([]);
    expect(out.failed).toHaveLength(2);
  });

  it("keeps looking past its sample when the anchor sample all misses", async () => {
    const places = Array.from({ length: 20 }, (_, i) => `P${i}`);
    const lookup: Lookup = async (place) => (place === "P19" ? { lat: 35, lng: 135 } : null);
    const out = await geocodeRoute(places, { lookup });
    expect(out.failed).toEqual([]);
    expect(out.found[19].uncertain).toBe(false);
  });

  it("tries variants of a name and the local name from the rename step", async () => {
    const asked: string[] = [];
    const lookup: Lookup = async (place) => {
      asked.push(place);
      return place === "Wakayama" ? WAKAYAMA : place === "Nishinosho Station" || place === "猿坂峠" ? { lat: 34.25, lng: 135.11 } : null;
    };
    const out = await geocodeRoute(["Nishinosho Sta., Wakayama", "Sarusaka-toge Pass, Wakayama"], { lookup, rename: async () => ({ "Sarusaka-toge Pass": "猿坂峠" }) });
    expect(asked).toContain("Nishinosho Station");
    expect(out.found.map((f) => f.uncertain)).toEqual([false, false]);
  });

  it("in Japan asks for local names up front, tries them after the document's own spelling, and keeps both names for display", async () => {
    const asked: string[] = [];
    const lookup: Lookup = async (place) => {
      asked.push(place);
      return place === "Wakayama" ? WAKAYAMA : place === "西念寺" ? { lat: 34.2547, lng: 135.1485 } : null;
    };
    let renameCalls = 0;
    const rename = async (names: string[]) => {
      renameCalls += 1;
      expect(names).toEqual(["Sainen-ji Temple"]);
      return { "Sainen-ji Temple": "西念寺" };
    };
    const out = await geocodeRoute(["Sainen-ji Temple, Wakayama"], { lookup, rename });
    expect(renameCalls).toBe(1);
    expect(asked.indexOf("西念寺")).toBeGreaterThan(asked.indexOf("Sainen-ji Temple"));
    expect(out.found[0]).toMatchObject({ name: "Sainen-ji Temple, Wakayama", shortName: "Sainen-ji Temple", localName: "西念寺", uncertain: false });
  });

  it("does not let a guessed local name beat a spelling that already found the place", async () => {
    const lookup: Lookup = async (place) =>
      place === "Wakayama" ? WAKAYAMA : place === "Kyoshi Station" ? { lat: 34.291, lng: 135.151, country: "jp" } : place === "京石駅" ? { lat: 34.5, lng: 135.43, country: "jp" } : null;
    const out = await geocodeRoute(["Kyoshi Sta., Wakayama"], { lookup, rename: async () => ({ "Kyoshi Sta.": "京石駅" }) });
    expect(out.found[0].point.lat).toBeCloseTo(34.291, 3);
  });

  it("does not ask for local names up front outside Japan", async () => {
    const rename = async () => {
      throw new Error("not needed");
    };
    const lookup: Lookup = async (place) => (place === "Paris" ? { lat: 48.85, lng: 2.35, country: "fr" } : place === "Louvre" ? { lat: 48.86, lng: 2.34, country: "fr" } : null);
    const out = await geocodeRoute(["Louvre, Paris"], { lookup, rename });
    expect(out.found[0].uncertain).toBe(false);
    expect(out.found[0].localName).toBeUndefined();
  });

  it("does not accept the region's own point for a place that is not the region", async () => {
    const lookup: Lookup = async (place) => (place === "Wakayama" || place === "Shrine" ? WAKAYAMA : null);
    const out = await geocodeRoute(["Shrine, Wakayama", "Other, Wakayama"], { lookup });
    expect(out.found).toEqual([]);
    expect(out.failed).toHaveLength(2);
  });

  it("falls back to the median of where the names land when they carry no region", async () => {
    const seen: (Parameters<Lookup>[1])[] = [];
    const lookup: Lookup = async (place, c) => {
      seen.push(c);
      return fakeLookup(place, c);
    };
    const out = await geocodeRoute(["Sainen-ji", "Mt. Kabuto"], { lookup });
    expect(out.found).toHaveLength(2);
    expect(seen.some((c) => c.bounds)).toBe(true);
  });

  it("anchors on where most unbounded hits cluster, not the median of far namesakes", async () => {
    const wakayama = { lat: 34.28, lng: 135.19, country: "jp" };
    const hits: Record<string, GeoPoint> = {
      "Mt. Takano": wakayama,
      "Mt. Fudatate": { lat: 34.29, lng: 135.2, country: "jp" },
      "Mt. Fudo": { lat: 36.5, lng: 137.8, country: "jp" },
      "Kosen-ji Temple": { lat: 36.6, lng: 138.6, country: "jp" },
    };
    const lookup: Lookup = async (place, c) => {
      if (!c.bounds) return hits[place] ?? null;
      return distanceKm(c.near!, wakayama) < 60 ? wakayama : null;
    };
    const out = await geocodeRoute(["Mt. Takano", "Mt. Fudatate", "Mt. Fudo", "Kosen-ji Temple"], { lookup });
    expect(out.failed).toHaveLength(0);
  });

  it("searches again near the middle of the route for stops that two namesakes put far away", async () => {
    const near = { lat: 34.29, lng: 135.15, country: "jp" };
    const lookup: Lookup = async (place, c) => {
      if (place === "Wakayama") return { lat: 33.8, lng: 135.6, country: "jp" };
      if (!c.bounds) return null;
      const around = distanceKm(c.near!, near) < 40;
      if (place === "Kosen-ji") return around ? null : { lat: 33.73, lng: 135.38, country: "jp" };
      if (place === "Takano") return around ? { lat: 34.3, lng: 135.17, country: "jp" } : { lat: 33.86, lng: 135.34, country: "jp" };
      return { lat: near.lat + Math.random() * 0.01, lng: near.lng + Math.random() * 0.01, country: "jp" };
    };
    const out = await geocodeRoute(["Kyoshi", "Kosen-ji", "Takano", "Iimori", "Fudatate"], { lookup, hopKm: 15, regionHint: "Wakayama" });
    const takano = out.found.find((f) => f.name === "Takano")!;
    expect(distanceKm(takano.point, near)).toBeLessThan(5);
    const kosen = out.found.find((f) => f.name === "Kosen-ji")!;
    expect(kosen.uncertain).toBe(true);
    expect(distanceKm(kosen.point, near)).toBeLessThan(10);
  });

  it("searches each stop only near the stop before it, so a far namesake is never taken", async () => {
    const boxes: number[] = [];
    const lookup: Lookup = async (place, c) => {
      if (place === "Wakayama") return WAKAYAMA;
      if (c.bounds) boxes.push(c.bounds.north - c.bounds.south);
      return place === "A" ? { lat: 34.05, lng: 135.19 } : place === "B" && c.bounds && c.bounds.north > 34.6 ? { lat: 34.6, lng: 135.19 } : null;
    };
    const out = await geocodeRoute(["A, Wakayama", "B, Wakayama"], { lookup, hopKm: 15 });
    expect(Math.min(...boxes)).toBeCloseTo((2 * 15) / 111, 2);
    expect(out.found[1].uncertain).toBe(true);
    expect(out.found[1].point.lat).toBeLessThan(34.1);
  });
});

describe("spikes", () => {
  const p = (lat: number, lng: number): GeoPoint => ({ lat, lng });
  it("finds a stop far off the line between the stops around it", () => {
    expect(spikes([p(34.25, 135.11), p(34.53, 134.99), p(34.27, 135.12), p(34.29, 135.15)])).toEqual([1]);
  });
  it("leaves an ordinary route, a short detour and missing stops alone", () => {
    expect(spikes([p(34.25, 135.11), null, p(34.27, 135.12), p(34.29, 135.15)])).toEqual([]);
    expect(spikes([p(34.0, 135.0), p(34.05, 135.05), p(34.1, 135.1)])).toEqual([]);
    expect(spikes([p(34.0, 135.0), p(34.04, 135.0), p(34.0, 135.01)])).toEqual([]);
  });
});

describe("geocodeRoute with a wrong namesake", () => {
  it("searches a far-off stop again near the line between its neighbors and, finding nothing, places it there as uncertain", async () => {
    const wrong: GeoPoint = { lat: 34.53, lng: 134.99 };
    const lookup: Lookup = async (place, c) => {
      const hit = place === "Wakayama" ? WAKAYAMA : ({ A: { lat: 34.25, lng: 135.11 }, Temple: wrong, B: { lat: 34.27, lng: 135.12 }, C: { lat: 34.29, lng: 135.15 } } as Record<string, GeoPoint>)[place];
      if (!hit) return null;
      const b = c.bounds;
      return b && (hit.lng < b.west || hit.lng > b.east || hit.lat < b.south || hit.lat > b.north) ? null : hit;
    };
    const out = await geocodeRoute(["A, Wakayama", "Temple, Wakayama", "B, Wakayama", "C, Wakayama"], { lookup });
    expect(out.found[1].uncertain).toBe(true);
    expect(distanceKm(out.found[1].point, out.found[0].point)).toBeLessThan(5);
  });
});

describe("nameVariants", () => {
  it("expands abbreviations, drops notes and cuts generic suffixes", () => {
    expect(nameVariants("Nishinosho Sta.")).toContain("Nishinosho Station");
    expect(nameVariants("Sutra Mound #2 (Former Shinpuku-ji Temple)")).toContain("Sutra Mound");
    expect(nameVariants("Sarusaka-toge Pass")).toEqual(["Sarusaka-toge Pass", "Sarusaka"]);
    expect(nameVariants("Mt. Kabuto")).toContain("Mount Kabuto");
  });
});

describe("regionHintOf", () => {
  it("takes the most mentioned prefecture of a document", () => {
    expect(regionHintOf("Wakayama Pref.\nWakayama City\nOsaka Pref.\nWakayamashi Sta.")).toBe("Wakayama");
    expect(regionHintOf("和歌山県の山道。和歌山県と大阪府の境。")).toBe("和歌山県");
    expect(regionHintOf("A walk in Paris")).toBeNull();
  });
});

describe("relaxedQueries", () => {
  it("turns の into a space, drops a generic tail, then keeps the longest word", () => {
    expect(relaxedQueries("白浜の三段壁")[0]).toBe("白浜 三段壁");
    expect(relaxedQueries("三段壁洞窟")).toContain("三段壁");
    expect(relaxedQueries("公園前")).toEqual([]);
    expect(relaxedQueries("白浜 三")).toEqual(["白浜"]);
  });
});

describe("findPlaces", () => {
  const hit = (name: string, lat: number, lng: number) => ({ name, lat: String(lat), lon: String(lng), display_name: `${name}, x`, address: { town: "白浜町", state: "和歌山県" } });
  const answer = (...bodies: unknown[]) => {
    const fetchMock = vi.fn();
    for (const b of bodies) fetchMock.mockResolvedValueOnce({ ok: true, json: async () => b });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  };
  afterEach(() => vi.unstubAllGlobals());
  geocodeSettings.nominatimGapMs = 0;

  it("keeps to Japan around the map, nearest first, with the region from the address", async () => {
    const fetchMock = answer([hit("far", 35.5, 139.7), hit("三段壁", 33.68, 135.34)]);
    const out = await findPlaces("三段壁", { near: { lat: 33.68, lng: 135.35 }, language: "ja" });
    const url = String(fetchMock.mock.calls[0][0]);
    for (const part of ["countrycodes=jp", "viewbox=", "addressdetails=1", "accept-language=ja"]) expect(url).toContain(part);
    expect(out.map((p) => p.name)).toEqual(["三段壁", "far"]);
    expect(out[0].region).toBe("白浜町, 和歌山県");
  });

  it("repeats a search inside the area when the answers are all far from the map", async () => {
    const fetchMock = answer([hit("道", 34.9, 139.9)], [hit("南紀白浜空港", 33.66, 135.36)]);
    const out = await findPlaces("南紀白浜", { near: { lat: 33.68, lng: 135.35 } });
    expect(String(fetchMock.mock.calls[0][0])).not.toContain("bounded");
    expect(String(fetchMock.mock.calls[1][0])).toContain("bounded=1");
    expect(out[0].name).toBe("南紀白浜空港");
  });

  it("keeps the far answer after the nearby partial matches", async () => {
    answer([hit("東京塔", 35.66, 139.75)], [hit("タワー食堂", 33.68, 135.34)]);
    const out = await findPlaces("東京 タワー", { near: { lat: 33.68, lng: 135.35 } });
    expect(out.map((p) => p.name)).toEqual(["タワー食堂", "東京塔"]);
  });

  it("returns the first answer when a looser request fails", async () => {
    const fetchMock = answer([hit("far", 35.5, 139.7)]);
    fetchMock.mockRejectedValueOnce(new Error("offline"));
    const out = await findPlaces("far", { near: { lat: 33.68, lng: 135.35 } });
    expect(out.map((p) => p.name)).toEqual(["far"]);
  });

  it("ranks the typed name before longer ones", async () => {
    answer([hit("南紀白浜空港線", 33.66, 135.36), hit("南紀白浜空港", 33.67, 135.37)]);
    const out = await findPlaces("南紀白浜空港", { near: { lat: 33.68, lng: 135.35 } });
    expect(out[0].name).toBe("南紀白浜空港");
  });

  it("ranks the typed name first however it is spaced, cased or widthed", async () => {
    const near = { lat: 33.68, lng: 135.35 };
    for (const [typed, name] of [["東京 タワー", "東京タワー"], ["shirahama", "Shirahama"], ["ｓｈｉｒａｈａｍａ", "Shirahama"]]) {
      answer([hit(`${name}駅`, 33.681, 135.351), hit(name, 33.69, 135.36)]);
      expect((await findPlaces(typed, { near }))[0].name).toBe(name);
    }
  });

  it("puts same-rank hits of different answers nearest first", async () => {
    answer([hit("寺mid", 34.5, 135.4)], [hit("寺far", 35.5, 139.7)]);
    const out = await findPlaces("寺", { near: { lat: 33.68, lng: 135.35 } });
    expect(out.map((p) => p.name)).toEqual(["寺mid", "寺far"]);
  });

  it("does not swallow an abort during a retry", async () => {
    const fetchMock = answer([hit("far", 35.5, 139.7)]);
    fetchMock.mockRejectedValueOnce(new DOMException("Aborted", "AbortError"));
    await expect(findPlaces("far", { near: { lat: 33.68, lng: 135.35 } })).rejects.toMatchObject({ name: "AbortError" });
  });

  it("names a Tokyo ward when the address has no town or city", async () => {
    answer([{ name: "x", lat: "35.68", lon: "139.75", address: { city_district: "千代田区", state: "東京都" } }]);
    expect((await findPlaces("x"))[0].region).toBe("千代田区, 東京都");
  });

  it("tries the looser spelling when nothing is found", async () => {
    const fetchMock = answer([], [hit("三段壁", 33.68, 135.34)]);
    const out = await findPlaces("白浜の三段壁", {});
    expect(decodeURIComponent(String(fetchMock.mock.calls[1][0]))).toContain("q=白浜 三段壁");
    expect(String(fetchMock.mock.calls[0][0])).not.toContain("countrycodes");
    expect(out[0].name).toBe("三段壁");
  });
});
