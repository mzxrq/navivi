(function () {
  var HOLD = 2.0, OUT = 0.4;
  var HIDE = {
    fade: { opacity: 0 },
    slide_up: { opacity: 0, y: 40 },
    pop: { opacity: 0, scale: 0 },
    drop: { opacity: 0, y: -40, rotation: -8, scale: 1.08 },
    stamp: { opacity: 0, scale: 1.7 },
    draw_on: { opacity: 0 },
  };
  var EASE = { pop: "back.out(1.7)", drop: "power2.out", stamp: "power2.out", slide_up: "power2.out", fade: "none", draw_on: "none" };

  function build(root, spec, gsap) {
    var w = spec.size[0], h = spec.size[1];
    root.style.position = "relative";
    root.style.overflow = "hidden";
    root.style.width = w + "px";
    root.style.height = h + "px";
    root.style.backgroundImage = "url(" + spec.background + ")";
    root.style.backgroundSize = "100% 100%";

    var tl = gsap.timeline({ paused: true });
    var spans = [];
    var items = []; // { els, start, dur, preset, out }
    var z = 1;

    function make(s) {
      var el = document.createElement("img");
      el.style.zIndex = z; // trails lie under the photos, as the footprints do on today's page
      el.src = s.src;
      el.style.position = "absolute";
      el.style.left = s.x + "px";
      el.style.top = s.y + "px";
      el.style.width = s.w + "px";
      el.style.height = s.h + "px";
      root.appendChild(el);
      var shown = { x: 0, y: 0, xPercent: -50, yPercent: -50, rotation: s.angle, scale: 1, opacity: 1 };
      gsap.set(el, shown);
      return { el: el, angle: s.angle };
    }

    function tween(p, preset, forward, at, dur) {
      var hide = Object.assign({}, HIDE[preset]);
      if (hide.rotation !== undefined) hide.rotation = p.angle + hide.rotation;
      var shown = { x: 0, y: 0, rotation: p.angle, scale: 1, opacity: 1 };
      var vars = forward ? { from: hide, to: shown } : { from: shown, to: hide };
      var to = Object.assign({}, vars.to, { duration: dur, ease: forward ? EASE[preset] : "power2.in", immediateRender: false });
      if (forward) gsap.set(p.el, hide); // hidden until its tween starts
      tl.fromTo(p.el, vars.from, to, at);
      spans.push([at, at + dur]);
    }

    function spawn(layer, parts, at, dur, forward, preset) {
      if (preset === "draw_on" && parts.length > 1) {
        var each = dur / parts.length;
        parts.forEach(function (p, k) { tween(p, "fade", forward, at + (forward ? k : parts.length - 1 - k) * each, each); });
      } else {
        parts.forEach(function (p) { tween(p, preset, forward, at, dur); });
      }
    }

    var L = spec.layers, P = spec.pieces, cursor = 0, end = 0;
    var groups = [
      ["photos", P.photos.map(function (s) { return [s]; })],
      ["trails", P.trails],
      ["stamp", [P.stamp]],
      ["powered_by", [P.powered_by[L.powered_by.place === "footer" ? "footer" : "center"]]],
    ];
    groups.forEach(function (g) {
      var layer = L[g[0]];
      if (layer.hidden) return;
      var lists = g[1], gap = layer.gap || 0;
      var start = layer.start === null ? cursor : layer.start;
      var last = null;
      lists.forEach(function (list, i) {
        if (!list.length) return;
        var at = start + i * gap;
        z = g[0] === "trails" ? 0 : 1;
        var parts = list.map(make);
        spawn(layer, parts, at, layer.duration, true, layer.in);
        items.push({ parts: parts, layer: layer });
        last = at + layer.duration;
      });
      if (last !== null) { cursor = last; end = Math.max(end, last); }
    });

    var duration = end + HOLD;
    items.forEach(function (it) { if (it.layer.out !== "none") spawn(it.layer, it.parts, duration - OUT, OUT, false, it.layer.out); });
    tl.set({}, {}, duration); // lets the timeline run to the full length even if the last tween ends earlier

    return {
      timeline: tl,
      duration: duration,
      busy: function (t) { return spans.some(function (s) { return t >= s[0] && t < s[1]; }); },
    };
  }

  globalThis.NaviviBoard = { build: build };
})();
