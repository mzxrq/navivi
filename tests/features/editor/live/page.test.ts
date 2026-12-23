// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import script from "../../../../src/features/editor/live/page.js?raw";

type Layer = { id: string; props: Record<string, unknown>; clone: (p: Record<string, unknown>) => Layer };
const layer = (id: string, props: Record<string, unknown> = {}): Layer => ({ id, props, clone: (p) => layer(id, { ...props, ...p }) });

interface Player {
  begin: (plan: string, base: string, frame?: number, color?: number[]) => Promise<void>;
  show: (frame: number) => Promise<void>;
  color: (rgb: number[]) => Promise<void>;
}
type Page = Window & { deckgl: { props: { layers: Layer[]; viewState?: object }; setProps: (p: object) => void }; livePlayer: Player; layer: typeof layer; ran: string[] };
const page = window as unknown as Page;

const walkTo = (n: number) => ({
  js: `(n) => { ran.push("walk " + n); const l = deckgl.props.layers.filter((x) => !x.id.startsWith("walker")); deckgl.setProps({ layers: [...l,
    layer("walker-trail", { at: n, getLineColor: [1, 2, 3] }), layer("walker-halo", { getFillColor: [1, 2, 3, 90] }), layer("walker-dot", { getLineColor: [1, 2, 3] })] });
    document.getElementById("dist").textContent = n + " km"; window.chain(n); }`,
  arg: n,
});
// Installs a card whose own function keeps its elements, as the stop chain does; then 60 steps, a photo from step 30 to 40.
const calls = [
  { js: `() => { const c = document.createElement("div"); c.id = "chain"; c.innerHTML = "<i></i><b id='dist'></b>"; document.body.append(c); window.chain = (n) => { c.firstChild.className = n > 20 ? "late" : "early"; }; }`, arg: null },
  ...Array.from({ length: 60 }, (_, i) => walkTo(i)),
];
calls[31] = { js: `async (src) => { const i = document.createElement("img"); i.id = "photo"; i.setAttribute("data-src", src); document.body.append(i); }`, arg: "live://a.png" } as never;
calls[41] = { js: `document.getElementById("photo").remove()`, arg: null } as never;
const shape = {
  fps: 24, size: [1920, 1080], color: [1, 2, 3], gradient: false, calls, frames: Array.from({ length: 60 }, (_, i) => i + 2), clips: [{ file: "a.mp4", start: 0 }],
  rings: [{ at: 10, x: 800.7, y: 400.2, color: [51, 51, 51] }], ring: { count: 1, gap: 0.6, seconds: 0.9, radius: 64 },
};
const plan = JSON.stringify(shape);
const look = () => ({
  body: document.getElementById("chain")!.outerHTML + (document.getElementById("photo")?.outerHTML ?? ""),
  layers: page.deckgl.props.layers.map((l) => [l.id, l.props]),
});
const of = (id: string) => page.deckgl.props.layers.find((l) => l.id === id)!.props;

beforeEach(() => {
  document.body.innerHTML = `<div id="deck-container"></div>`;
  document.querySelectorAll("svg").forEach((s) => s.remove());
  Object.assign(window, { layer, ran: [], livePlayer: undefined });
  page.deckgl = { props: { layers: [layer("prior-trail"), layer("pins")], viewState: { zoom: 3 } }, setProps(p) { this.props = { ...this.props, ...p }; } };
  (0, eval)(script);
});

describe("the live walk's page", () => {
  it("shows the same after a jump as playing straight there", async () => {
    await page.livePlayer.begin(plan, "asset://x/");
    const straight: Record<number, unknown> = {};
    for (let f = 0; f < 60; f++) {
      await page.livePlayer.show(f);
      straight[f] = look();
    }
    for (const f of [35, 5, 50, 33, 0, 59, 21, 19, 45]) {
      await page.livePlayer.show(f);
      expect(look(), `frame ${f}`).toEqual(straight[f]);
    }
    expect(JSON.stringify(straight[35])).toContain("asset://x/a.png"); // its own folder
  });

  it("draws only the newest of many", async () => {
    await page.livePlayer.begin(plan, "");
    page.ran.length = 0;
    await Promise.all([5, 50, 20, 40, 8].map((f) => page.livePlayer.show(f)));
    expect(document.getElementById("dist")!.textContent).toBe("8 km");
    expect(page.ran).not.toContain("walk 40");
  });

  it("colors the line, the ring around the walker and its dot, also after a jump", async () => {
    await page.livePlayer.begin(plan, "", 12);
    await page.livePlayer.color([200, 0, 0]);
    for (const f of [12, 50, 3]) {
      await page.livePlayer.show(f);
      expect([of("walker-trail").getLineColor, of("prior-trail").getLineColor, of("walker-halo").getFillColor, of("walker-dot").getLineColor]).toEqual([
        [200, 0, 0], [200, 0, 0], [200, 0, 0, 90], [200, 0, 0]]);
    }
    expect(of("pins")).toEqual({});
    await page.livePlayer.color([1, 2, 3]); // back to the recorded color
    expect(of("walker-dot").getLineColor).toEqual([1, 2, 3]);
  });

  it("leaves a line in height colors as it is", async () => {
    await page.livePlayer.begin(JSON.stringify({ ...shape, gradient: true }), "", 12, [200, 0, 0]);
    expect(of("walker-trail").getLineColor).toEqual([1, 2, 3]);
    expect(of("walker-dot").getLineColor).toEqual([200, 0, 0]);
  });

  it("draws a ring only in its frames, as the recorder paints it", async () => {
    await page.livePlayer.begin(plan, "");
    const circles = async (f: number) => {
      await page.livePlayer.show(f);
      return [...document.querySelectorAll("#live-rings circle")];
    };
    expect(await circles(9)).toHaveLength(0);
    const [white, ring] = await circles(20); // 10 frames in: u = 10/24/0.9
    const u = 10 / 24 / 0.9;
    expect(ring.getAttribute("r")).toBe(String(Math.trunc(14 + 50 * u * u * (3 - 2 * u))));
    expect([ring.getAttribute("cx"), ring.getAttribute("cy"), white.getAttribute("stroke-width"), ring.getAttribute("stroke-width")]).toEqual(["800", "400", "9", "4"]);
    expect(await circles(10 + 22)).toHaveLength(0);
  });

  it("calls a map ready with slow tiles, not one without its style or whose tiles cannot be fetched", async () => {
    vi.useFakeTimers();
    for (const [styled, broken, answer] of [[false, false, "failed"], [true, true, "failed"], [true, false, "ready"]] as const) {
      const said: any[] = [];
      vi.spyOn(window, "postMessage").mockImplementation(((m: any) => said.push(m)) as never);
      let onError = () => undefined as void;
      Object.assign(page.deckgl, { getMapboxMap: () => ({ on: (_: string, f: () => void) => (onError = f), loaded: () => false, getStyle: () => (styled ? { layers: [] } : undefined) }) });
      const stop = new AbortController();
      const add = window.addEventListener.bind(window);
      vi.spyOn(window, "addEventListener").mockImplementation(((type: string, f: any) => add(type, f, { signal: stop.signal })) as never);
      (0, eval)(script);
      window.dispatchEvent(new MessageEvent("message", { source: window, data: { plan, base: "", frame: 0, color: [1, 2, 3] } }));
      await vi.advanceTimersByTimeAsync(1000);
      if (broken) onError();
      await vi.advanceTimersByTimeAsync(20000);
      stop.abort();
      expect(Object.keys(said.filter((m) => m.ready || m.failed).pop() ?? {})).toEqual([answer]);
      vi.restoreAllMocks();
    }
    vi.useRealTimers();
  });

  it("says that it failed when an instruction fails", async () => {
    await expect(page.livePlayer.begin(JSON.stringify({ ...shape, calls: [{ js: "() => { throw new Error('no map') }", arg: null }], frames: [1] }), "")).rejects.toThrow("no map");
  });
});
