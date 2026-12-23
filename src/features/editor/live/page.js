// Runs inside a live walk's page (LiveWalks.tsx sends it as text): replays the recorder's instructions up to any frame. Notes: .agents/CODEMAP.md
(() => {
  const EVERY = 24;
  const compiled = new Map();
  const run = (call) => {
    if (call.css) {
      const style = document.createElement("style");
      style.textContent = call.css;
      document.head.append(style);
      return;
    }
    let code = compiled.get(call.js);
    if (!code) {
      try {
        code = new Function(`return (${call.js}\n);`);
      } catch {
        code = new Function(call.js); // statements, not one expression
      }
      compiled.set(call.js, code);
    }
    const value = code();
    return typeof value === "function" ? value(call.arg) : value;
  };

  // The page's own elements are put back as they were, never copies: its functions (__chainWindow) hold on to them.
  const isOverMap = (el) => !el.contains(document.getElementById("deck-container")) && !/^(SCRIPT|STYLE)$/.test(el.tagName);
  const note = (node) => ({
    node,
    text: node.nodeType === 1 ? null : node.nodeValue,
    attrs: node.nodeType === 1 ? [...node.attributes].map((a) => [a.name, a.value]) : [],
    kids: [...node.childNodes].map(note),
  });
  const putBack = (n, pictures) => {
    if (n.text !== null) {
      if (n.node.nodeValue !== n.text) n.node.nodeValue = n.text;
      return n.node;
    }
    for (const { name } of [...n.node.attributes]) if (!n.attrs.some(([k]) => k === name)) n.node.removeAttribute(name);
    for (const [k, v] of n.attrs) {
      if (n.node.getAttribute(k) === v) continue;
      n.node.setAttribute(k, v);
      if (k === "src" && n.node.decode) pictures.push(n.node.decode().catch(() => undefined));
    }
    const kids = n.kids.map((k) => putBack(k, pictures));
    if (kids.length !== n.node.childNodes.length || kids.some((k, i) => k !== n.node.childNodes[i])) n.node.replaceChildren(...kids);
    return n.node;
  };
  const snapshot = () => ({
    layers: window.deckgl.props.layers || [],
    viewState: window.deckgl.props.viewState,
    over: [...document.body.children].filter(isOverMap).map(note),
  });
  const restore = async (s) => {
    const pictures = [];
    const over = s.over.map((n) => putBack(n, pictures));
    for (const el of [...document.body.children]) if (isOverMap(el) && !over.includes(el)) el.remove();
    document.body.append(...over.filter((el) => el.parentNode !== document.body));
    // deck.gl never takes a finished layer back: a clone of it.
    window.deckgl.setProps({ layers: s.layers.map((l) => l.clone({})), ...(s.viewState ? { viewState: s.viewState } : {}) });
    await Promise.all(pictures);
  };

  let plan = null;
  let calls = [];
  let at = 0;
  let color = null;
  const snapshots = new Map();
  const step = async () => {
    await run(calls[at]);
    at += 1;
  };

  const paint = () => {
    if (!color) return;
    const line = { getLineColor: color, updateTriggers: { getLineColor: color.join() } };
    const looks = {
      "prior-trail": line,
      "walker-trail": plan.gradient ? null : line,
      "walker-halo": { getFillColor: [...color, 90], updateTriggers: { getFillColor: color.join() } },
      "walker-dot": line,
    };
    window.deckgl.setProps({ layers: (window.deckgl.props.layers || []).map((l) => (l && looks[l.id] ? l.clone(looks[l.id]) : l)) });
  };

  // ripple.py's ripple_frame, drawn instead of painted.
  const SVG = "http://www.w3.org/2000/svg";
  const drawRings = (frame) => {
    let svg = document.getElementById("live-rings");
    if (!svg) {
      svg = document.createElementNS(SVG, "svg");
      svg.id = "live-rings";
      svg.setAttribute("style", `position:fixed;left:0;top:0;width:${plan.size[0]}px;height:${plan.size[1]}px;z-index:2147483647;pointer-events:none`);
      document.documentElement.append(svg);
    }
    const { count, gap, seconds, radius } = plan.ring;
    const k = plan.size[1] / 1080;
    const circles = [];
    for (const ring of plan.rings) {
      for (let n = 0; n < count; n++) {
        const u = ((frame - ring.at) / plan.fps - n * gap) / seconds;
        if (u < 0 || u >= 1) continue;
        const r = Math.trunc(k * (14 + (radius - 14) * u * u * (3 - 2 * u)));
        const outlines = [["#fff", Math.max(3, Math.trunc(9 * k))], [`rgb(${ring.color})`, Math.max(2, Math.trunc(4 * k))]];
        const g = document.createElementNS(SVG, "g");
        g.setAttribute("opacity", String(1 - u));
        for (const [stroke, width] of outlines) {
          const c = document.createElementNS(SVG, "circle");
          for (const [name, v] of Object.entries({ cx: Math.trunc(ring.x), cy: Math.trunc(ring.y), r, fill: "none", stroke, "stroke-width": width })) c.setAttribute(name, String(v));
          g.append(c);
        }
        circles.push(g);
      }
    }
    svg.replaceChildren(...circles);
  };

  const draw = async (frame) => {
    const want = plan.frames[frame];
    if (want < at || want - at > EVERY) {
      const from = Math.min(Math.floor(want / EVERY), snapshots.size - 1) * EVERY;
      await restore(snapshots.get(from));
      at = from;
    }
    while (at < want) await step();
    paint();
    drawRings(frame);
  };

  let next = null;
  let drawing = null;
  const drain = async () => {
    try {
      while (next !== null) {
        const frame = next;
        next = null;
        await draw(frame);
      }
    } finally {
      drawing = null;
    }
  };
  const show = (frame) => {
    next = Math.max(0, Math.min(plan.frames.length - 1, frame));
    return (drawing ??= drain());
  };

  window.livePlayer = {
    async begin(text, base, frame = 0, rgb = null) {
      plan = JSON.parse(text.replaceAll("live://", base));
      calls = plan.calls;
      color = rgb;
      snapshots.set(0, snapshot());
      while (at < calls.length) {
        await step();
        if (at % EVERY) continue;
        snapshots.set(at, snapshot());
        await new Promise((r) => setTimeout(r)); // lets the app's own picture move on
      }
      await show(frame);
    },
    show,
    color(rgb) {
      color = rgb;
      return plan && !drawing ? Promise.resolve(paint()) : Promise.resolve(drawing);
    },
  };

  const tell = (message) => parent.postMessage(message, "*");
  const until = async (done, ms) => {
    for (const end = Date.now() + ms; !done() && Date.now() < end; ) await new Promise((r) => setTimeout(r, 50));
    return done();
  };
  const styled = (map) => {
    try {
      return !!map.getStyle();
    } catch {
      return false; // still on its way
    }
  };
  const fail = (e) => tell({ failed: String((e && e.message) || e) });
  addEventListener("message", async (event) => {
    if (event.source !== parent) return;
    const m = event.data;
    try {
      if (m.plan) {
        if (!(await until(() => window.deckgl, 10000))) throw new Error("The map did not start.");
        const map = window.deckgl.getMapboxMap && window.deckgl.getMapboxMap();
        let tiles = false;
        let broken = false;
        if (map) {
          map.on("data", (e) => (tiles = tiles || !!e.tile));
          map.on("error", () => (broken = true));
        }
        await window.livePlayer.begin(m.plan, m.base, m.frame, m.color);
        await until(() => !map || map.loaded(), 4000);
        if (map && (!styled(map) || (broken && !tiles))) throw new Error("The map did not load."); // slow tiles are fine
        tell({ ready: true });
      } else if (m.show !== undefined) await show(m.show);
      else if (m.color) await window.livePlayer.color(m.color);
    } catch (e) {
      fail(e);
    }
  });
})();
