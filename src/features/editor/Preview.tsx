import { useEffect, useMemo, useRef, useState } from "react";
import { t } from "@lingui/core/macro";
import { Maximize, Maximize2, Minimize2, Pause, Play, SkipBack } from "../../components/ui/icons";
import { openContextMenu } from "../../components/ui/menuItems";
import { Tip } from "../../components/ui/Tip";
import { cardOf, DEFAULT_EXTRA_VOLUME, fadeIns, isPending, laneOff, layout, musicVolumeAt, narrationStart, Overlay, placedCues, placedOverlays, type PlacedOverlay, placedTexts, PlacedText, segmentAt, soundLane, speedOf, trimmedLength, TimelineData, wipeShown } from "./model";
import { hexToRgb } from "../../utils/color";
import { Slider } from "../../components/ui/Slider";
import { formatTime, mediaUrl, player, usePlayerTime, usePlaying } from "./player";
import { clearMargin, type CardBox } from "../../utils/cardClearance";
import { OverlayLayer } from "./overlays";
import { fullScreen, useFullScreen } from "./fullScreen";
import { CardScopeSwitch } from "./CardScopeSwitch";
import type { Selection } from "./TimelinePane";
import { LiveWalks } from "./live/LiveWalks";
import { PartCover } from "./BackgroundStatus";
import { pieceOf, type LiveWalk } from "./live/livePage";
import { videoStops } from "../../utils/courses";
import { walkColor } from "../../utils/walkColor";
import { useLineColorDraft } from "../../utils/lineColorDraft";
import { useWorkspace } from "../../hooks/useWorkspace";
import { useBackground } from "../../hooks/useBackgroundWork";
import {
  DEFAULT_TEXT_KICKER_STYLE,
  DEFAULT_TEXT_SUBTITLE_STYLE,
  DEFAULT_TEXT_TITLE_STYLE,
  resolveCaptionStyle,
  TEXT_DEFAULT_MARGIN,
  textBlockCenterY,
  lineFrame,
  lineMotion,
  itemAnimation,
  stackedLineYs,
  textStyleToCss,
  applyLineMargins,
  wrapText,
} from "../../utils/textStyle";

interface PreviewProps {
  timeline: TimelineData;
  projectDir: string;
  selection: Selection;
  onSelect: (s: Selection) => void;
  commit: (t: TimelineData) => void;
  onCardEdit?: (id: string, patch: Partial<Overlay>) => void;
  large: boolean;
  onToggleLarge: () => void;
  walks: LiveWalk[];
  makingWalks: number[];
  onNeedWalk: (leg: number) => void;
}


// Wraps to max_chars_per_line, then drops each line's closing 。/、 so the caption box
// is even on both sides (same as _subtitle_display_text in the export).
const subtitleDisplayText = (text: string, maxChars: number) =>
  wrapText(
    text
      .trim()
      .split(/\r?\n/)
      .map((line) => line.trim())
      .join("\n"),
    maxChars,
  )
    .split("\n")
    .map((line) => line.trim().replace(/[。、]+$/, "").trimEnd() || line.trim())
    .join("\n");

const STACK = { bottom: "flex-col-reverse justify-start", middle: "flex-col justify-center", top: "flex-col justify-start" } as const;

function SubtitleOverlay({ cues, cards }: { cues: ReturnType<typeof placedCues>; cards: PlacedOverlay[] }) {
  const { settings } = useWorkspace();
  const time = usePlayerTime();
  // Same look and placement the export burns in (caption_style + this subtitle's own style); subtitles up at the
  // same time in the same place stack, as libass stacks them.
  const places = new Map<string, { cue: (typeof cues)[number]; caption: ReturnType<typeof resolveCaptionStyle> }[]>();
  for (const cue of cues) {
    if (time < cue.globalStart || time >= cue.globalEnd) continue;
    const caption = resolveCaptionStyle(settings, cue.style);
    const key = `${caption.position}:${caption.margin_v}`;
    places.set(key, [...(places.get(key) ?? []), { cue, caption }]);
  }
  return [...places].map(([key, lines]) => {
    const { position } = lines[0].caption;
    const boxes: CardBox[] = cards.filter((o) => o.card && time >= o.globalStart && time < o.globalEnd).map((o) => [o.x, o.y, o.width, o.height]);
    // Same block height the export estimates: unboxed lines at 1.25 x the font size.
    const blockH = lines.reduce((h, { cue, caption }) => {
      const boxed = caption.background && caption.background_radius > 0;
      const n = subtitleDisplayText(cue.text, caption.max_chars_per_line).split("\n").length;
      return h + n * caption.font_size * (boxed ? 1 : 1.25) + (boxed ? 0.6 * Math.max(caption.outline_width, 9) : 0);
    }, 0);
    const margin_v = boxes.length ? clearMargin(position, lines[0].caption.margin_v, blockH, boxes) : lines[0].caption.margin_v;
    const edge = `${(margin_v / 1080) * 100}cqh`;
    return (
      <div
        key={key}
        className={`absolute inset-0 flex ${STACK[position]} items-center px-6 pointer-events-none`}
        style={{
          containerType: "size",
          paddingBottom: position === "bottom" ? edge : undefined,
          paddingTop: position === "top" ? edge : undefined,
        }}
      >
        {lines.map(({ cue, caption }) => (
          <span key={cue.id} style={textStyleToCss(caption)} className="max-w-[85%] rounded-md leading-snug text-center whitespace-pre-line">
            {subtitleDisplayText(cue.text, caption.max_chars_per_line)}
          </span>
        ))}
      </div>
    );
  });
}

const rgba = (hex: string, opacity: number) => `rgba(${hexToRgb(hex).join(", ")}, ${opacity})`;

// The band behind a text item and its soft edge, drawn like the export (vdoexporter._text_box_events).
export function TextBoxBand({ item, cq }: { item: PlacedText; cq: (px: number) => string }) {
  const time = usePlayerTime();
  const box = item.box;
  if (!box || !(box.height > 0)) return null;
  const shown = box.fade_in ? Math.min(1, Math.max(0, (time - item.globalStart) / box.fade_in)) : 1;
  const height = Math.min(1080, box.height);
  const fade = item.position === "top" || item.position === "bottom" ? Math.max(0, Math.min(400, box.fade ?? 56)) : 0;
  const solid = rgba(box.color, box.opacity);
  const bottom = item.position === "bottom";
  const middle = item.position !== "top" && !bottom;
  return (
    <>
      <div
        className="absolute left-0 right-0"
        style={{ height: cq(height), background: solid, opacity: shown, ...(bottom ? { bottom: 0 } : middle ? { top: cq((1080 - height) / 2) } : { top: 0 }) }}
      />
      {fade > 0 && (
        <div
          className="absolute left-0 right-0"
          style={{
            height: cq(fade),
            opacity: shown,
            background: `linear-gradient(${bottom ? "to top" : "to bottom"}, ${solid}, ${rgba(box.color, 0)})`,
            ...(bottom ? { bottom: cq(height) } : { top: cq(height) }),
          }}
        />
      )}
    </>
  );
}

// The outro's content moves with its title box's height, as the export does (content_shift).
export function ShiftedLayer({ texts, children }: { texts: PlacedText[]; children: React.ReactNode }) {
  const time = usePlayerTime();
  const x = texts.find((y) => y.kind === "outro" && typeof y.box?.base === "number" && time >= y.globalStart && time < y.globalEnd);
  const shift = x ? x.box!.height - x.box!.base! : 0;
  return (
    <>
      {shift !== 0 && <div className="absolute inset-0" style={{ background: "#131C2E" }} />}
      <div className="absolute inset-0 isolate" style={shift ? { transform: `translateY(${(shift / 1080) * 100}cqh)` } : undefined}>
        {children}
      </div>
    </>
  );
}

// Text-track items: centred title + subtitle, animated like the export (introclip.title_events).
function TextOverlay({ texts, covers, projectDir }: { texts: PlacedText[]; covers: Map<string, string>; projectDir: string }) {
  const time = usePlayerTime();
  const [missing, setMissing] = useState<ReadonlySet<string>>(new Set());
  // A burned-in title is in its clip's picture; it is drawn live only over the clip's title-free band (outrocard cover).
  const cover = (x: PlacedText) => (x.burned_in ? covers.get(x.segmentId) : undefined);
  const active = texts.filter((x) => {
    const c = cover(x);
    return (!x.burned_in || (c && !missing.has(c))) && time >= x.globalStart && time < x.globalEnd;
  });
  if (!active.length) return null;
  const cq = (px: number) => `${(px / 1080) * 100}cqh`;
  return (
    <div className="absolute inset-0 pointer-events-none" style={{ containerType: "size" }}>
      {active.map((x) => {
        const card = cardOf(x);
        const cardUrl = card && mediaUrl(projectDir, card.path);
        if (card && cardUrl && !missing.has(cardUrl)) {
          const shown = wipeShown(card, time - x.globalStart, x.globalEnd - x.globalStart);
          return (
            <img
              key={x.id}
              src={cardUrl}
              alt={x.title.text}
              className="absolute max-w-none"
              style={{ left: cq(card.x), top: cq(card.y), width: cq(card.width), height: cq(card.height), clipPath: shown < 1 ? `inset(0 ${(1 - shown) * 100}% 0 0)` : undefined }}
              onError={() => setMissing((s) => new Set(s).add(cardUrl))}
            />
          );
        }
        const title = { ...DEFAULT_TEXT_TITLE_STYLE, ...(x.title.style ?? {}) };
        const sub = { ...DEFAULT_TEXT_SUBTITLE_STYLE, ...(x.subtitle.style ?? {}) };
        const hasTitle = !!x.title.text.trim();
        const hasSub = !!x.subtitle.text.trim();
        const t = time - x.globalStart;
        const dur = x.globalEnd - x.globalStart;
        const paired = hasTitle && hasSub;
        const tm = lineMotion("title", x.title.animation, x.title.delay, itemAnimation(x), dur, paired);
        const sm = lineMotion("subtitle", x.subtitle.animation, x.subtitle.delay, itemAnimation(x), dur, paired);
        const tf = lineFrame(t, dur, tm.animation, tm.delay);
        const sf = lineFrame(t, dur, sm.animation, sm.delay);
        // Same anchors as the export: the block's left/centre/right edge, vertically centred.
        const side = cq(x.margin_h ?? TEXT_DEFAULT_MARGIN);
        const place: React.CSSProperties =
          x.align === "left"
            ? { left: side, transformOrigin: "left center" }
            : x.align === "right"
              ? { right: side, transformOrigin: "right center" }
              : { left: "50%", transformOrigin: "center" };
        const shift = x.align === "left" ? "translate(0, -50%)" : x.align === "right" ? "translate(0, -50%)" : "translate(-50%, -50%)";
        const kicker = { ...DEFAULT_TEXT_KICKER_STYLE, ...(x.kicker?.style ?? {}) };
        const hasKicker = !!x.kicker?.text.trim();
        const km = lineMotion("kicker", x.kicker?.animation, x.kicker?.delay, itemAnimation(x), dur, paired);
        const kf = lineFrame(t, dur, km.animation, km.delay);
        const cy = textBlockCenterY(x.position, x.margin_v, title.font_size, sub.font_size, hasTitle, hasSub, hasKicker ? kicker.font_size : 0);
        const { kickerY, titleY, subY } = applyLineMargins(
          x.position,
          stackedLineYs(cy, kicker.font_size, title.font_size, sub.font_size, hasKicker, hasTitle, hasSub),
          { kicker: x.kicker?.margin_top, title: x.title.margin_top, subtitle: x.subtitle.margin_top },
          { kicker: hasKicker, title: hasTitle, subtitle: hasSub },
        );
        const line = "absolute whitespace-nowrap leading-none";
        // wipe_out: an edge sweeping down from the top to the box's bottom over the item's last seconds (export: _wipe_tag).
        const wiped = x.wipe_out ? Math.min(1, Math.max(0, (t - (dur - x.wipe_out)) / x.wipe_out)) : 0;
        const reach = x.position === "top" && x.box?.height ? Math.min(1080, x.box.height + (x.box.fade ?? 56)) : 1080;
        return (
          <div
            key={x.id}
            className="absolute inset-0"
            style={wiped > 0 ? { clipPath: `inset(${cq(wiped * reach)} 0 0 0)` } : undefined}
          >
            {cover(x) && (
              <img
                src={cover(x)}
                alt=""
                className="absolute top-0 left-0 w-full"
                onError={() => setMissing((s) => new Set(s).add(cover(x)!))}
              />
            )}
            <TextBoxBand item={x} cq={cq} />
            {hasKicker && kf.opacity > 0 && (
              <span
                className={line}
                style={{ ...textStyleToCss(kicker), ...place, top: cq(kickerY + kf.rise), opacity: kf.opacity * kicker.opacity, transform: `${shift} scale(${kf.scale})` }}
              >
                {x.kicker!.text}
              </span>
            )}
            {hasTitle && tf.opacity > 0 && (
              <span
                className={line}
                style={{ ...textStyleToCss(title), ...place, top: cq(titleY + tf.rise), opacity: tf.opacity * title.opacity, transform: `${shift} scale(${tf.scale})` }}
              >
                {x.title.text}
              </span>
            )}
            {hasSub && sf.opacity > 0 && (
              <span
                className={line}
                style={{ ...textStyleToCss(sub), ...place, top: cq(subY + sf.rise), opacity: sf.opacity * sub.opacity, transform: `${shift} scale(${sf.scale})` }}
              >
                {x.subtitle.text}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}

const IDLE_MS = 3000;
const nothing = () => undefined;

/** True once nothing has moved for a while in full screen; `wake` starts the wait again. */
function useIdle(on: boolean) {
  const [idle, setIdle] = useState(false);
  const timer = useRef(0);
  const wake = () => {
    window.clearTimeout(timer.current);
    setIdle(false);
    if (on) timer.current = window.setTimeout(() => setIdle(true), IDLE_MS);
  };
  useEffect(() => {
    wake();
    return () => window.clearTimeout(timer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [on]);
  return { idle: on && idle, wake };
}

function Timecode({ total }: { total: number }) {
  const time = usePlayerTime();
  return (
    <span className="text-[12px] tabular-nums text-zinc-500 dark:text-zinc-400">
      {formatTime(time)} <span className="text-zinc-300 dark:text-zinc-600">/</span> {formatTime(total)}
    </span>
  );
}

function SeekBar({ total }: { total: number }) {
  const time = usePlayerTime();
  return <Slider value={time} min={0} max={total} step={0.1} label={t`Timeline`} format={(s) => formatTime(s, false)} onChange={(s) => player.set({ time: s })} disabled={!total} className="flex-1 mx-3" />;
}

export function Preview({ timeline, projectDir, selection, onSelect, commit, onCardEdit, large, onToggleLarge, walks, makingWalks, onNeedWalk }: PreviewProps) {
  const { pageLayout, listing, stage } = useBackground();
  const { waypoints, settings } = useWorkspace();
  const dragged = useLineColorDraft();
  const colorOf = (leg: number) => {
    const stop = videoStops(waypoints)[leg - 1];
    return stop && dragged?.id === stop.id ? dragged.color : walkColor(stop ?? {}, settings);
  };
  const live = useRef(new Set<number>());
  const videoRef = useRef<HTMLVideoElement>(null);
  const fadeRef = useRef<HTMLVideoElement>(null);
  const voiceRef = useRef<HTMLAudioElement>(null);
  const musicRef = useRef<HTMLAudioElement>(null);
  const extraRef = useRef<HTMLAudioElement>(null);
  const loaded = useRef({ voice: "", music: "", extra: "" });
  // Capped at 100% here; the export plays a louder clip louder. (A Web Audio gain for >100% silenced the
  // shared narration element in the app window, every clip after the first loud one, 2026-11-13.)
  const setLevel = (el: HTMLAudioElement, level: number) => {
    el.volume = Math.min(1, level);
  };
  // Unlinked narration plays at its own timeline time, one element per clip, alongside the rest.
  const freeVoices = useRef(new Map<string, HTMLAudioElement>());
  const syncFree = (time: number, isPlaying: boolean) => {
    const { placed, projectDir } = stateRef.current;
    const active = new Set<string>();
    for (const p of placed) {
      const seg = p.seg;
      if (!p.free) continue;
      const want = time - narrationStart(p);
      if (want < 0 || want >= (seg.audioDuration ?? 0)) continue;
      active.add(seg.id);
      let el = freeVoices.current.get(seg.id);
      if (!el) {
        el = new Audio();
        el.crossOrigin = "anonymous";
        el.preload = "auto";
        freeVoices.current.set(seg.id, el);
      }
      const src = mediaUrl(projectDir, seg.audio);
      if (el.dataset.src !== src) {
        el.src = src;
        el.dataset.src = src;
      }
      setLevel(el, seg.muted || laneOff(stateRef.current.timeline, "voice") ? 0 : Math.max(0, seg.volume));
      if (Math.abs(el.currentTime - want) > (isPlaying ? 0.35 : 0.03)) el.currentTime = want;
      if (isPlaying) el.play().catch(() => undefined);
      else el.pause();
    }
    for (const [id, el] of freeVoices.current) if (!active.has(id)) el.pause();
  };
  const soundEls = useRef(new Map<string, HTMLAudioElement>());
  const syncSounds = (time: number, isPlaying: boolean) => {
    const { timeline, projectDir } = stateRef.current;
    const active = new Set<string>();
    for (const s of timeline.sounds ?? []) {
      const local = time - s.start;
      if (local < 0 || local >= s.length || laneOff(timeline, soundLane(s))) continue;
      active.add(s.id);
      let el = soundEls.current.get(s.id);
      if (!el) {
        el = new Audio();
        el.preload = "auto";
        soundEls.current.set(s.id, el);
      }
      const src = mediaUrl(projectDir, s.path);
      if (el.dataset.src !== src) {
        el.src = src;
        el.dataset.src = src;
      }
      setLevel(el, Math.max(0, s.volume));
      const want = s.trimIn + local;
      if (Math.abs(el.currentTime - want) > (isPlaying ? 0.35 : 0.03)) el.currentTime = want;
      if (isPlaying) el.play().catch(() => undefined);
      else el.pause();
    }
    for (const [id, el] of soundEls.current) if (!active.has(id)) el.pause();
  };
  const playing = usePlaying();

  const { placed, total } = useMemo(() => layout(timeline), [timeline]);
  const cues = useMemo(() => placedCues(timeline, placed), [timeline, placed]);
  const cardBoxes = useMemo(() => placedOverlays(timeline, placed).filter((o) => o.card), [timeline, placed]);
  const texts = useMemo(() => placedTexts(timeline, placed), [timeline, placed]);
  const fades = useMemo(() => fadeIns(placed), [placed]);
  const covers = useMemo(
    () => new Map(timeline.segments.filter((s) => s.video).map((s) => [s.id, mediaUrl(projectDir, s.video.replace(/\.mp4$/i, ".title_bg.png"))])),
    [timeline.segments, projectDir],
  );

  const stateRef = useRef({ placed, total, timeline, projectDir, fades, walks });
  stateRef.current = { placed, total, timeline, projectDir, fades, walks };

  const sync = (time: number, isPlaying: boolean) => {
    const { placed, timeline, projectDir, fades, walks } = stateRef.current;
    const video = videoRef.current;
    const fadeVideo = fadeRef.current;
    const voice = voiceRef.current;
    const music = musicRef.current;
    const extra = extraRef.current;
    if (!video || !voice || !music || !extra) return;

    syncFree(time, isPlaying);
    syncSounds(time, isPlaying);
    const p = segmentAt(placed, time);
    if (!p) {
      if (fadeVideo) fadeVideo.style.opacity = "0";
      video.pause();
      voice.pause();
      music.pause();
      extra.pause();
      return;
    }
    const seg = p.seg;
    const local = Math.max(0, time - p.start);
    // Dissolving in from the clip before, as the export does: its last frame fades out over this
    // clip's opening.
    const index = placed.indexOf(p);
    const fade = fades[index] ?? 0;
    const fading = fade > 0 && local < fade;
    const fadeIn = fading ? local / fade : 1;
    // The walk's live page is over its video, which then rests (LiveWalks).
    const liveLeg = (s: typeof seg | undefined) => {
      const leg = s && pieceOf(walks, s)?.leg;
      return leg !== undefined && live.current.has(leg) ? leg : null;
    };
    const liveHere = liveLeg(seg);
    if (fadeVideo) {
      // The outgoing clip's last frame is loaded while that clip still plays, so it is on screen
      // the instant the dissolve starts instead of after a load gap.
      const from = fading ? placed[index - 1]?.seg : (fades[index + 1] ?? 0) > 0 ? seg : undefined;
      const unmade = !!from && isPending(from); // no file to ask for
      if (from && !unmade) {
        const src = mediaUrl(projectDir, from.video);
        // Compared with the element itself, not a remembered string, so a remounted <video> reloads.
        if (fadeVideo.getAttribute("src") !== src) fadeVideo.src = src;
        const last = Math.max(0, from.trimOut - 0.04);
        if (Math.abs(fadeVideo.currentTime - last) > 0.05) fadeVideo.currentTime = last;
      }
      const leaving = fading ? liveLeg(from) : null;
      fadeVideo.style.opacity = fading && from && (leaving === null || leaving === liveHere) ? String(1 - fadeIn) : "0";
      if (unmade) fadeVideo.style.opacity = "0";
    }

    const resting = liveHere !== null || isPending(seg);
    const videoSrc = mediaUrl(projectDir, seg.video);
    if (!isPending(seg) && video.getAttribute("src") !== videoSrc) video.src = videoSrc;
    const holding = local >= trimmedLength(seg);
    const wantVideo = seg.trimIn + Math.min(local, trimmedLength(seg)) * speedOf(seg);
    if (video.playbackRate !== speedOf(seg)) video.playbackRate = speedOf(seg);
    if (!resting && Math.abs(video.currentTime - wantVideo) > (isPlaying ? 0.35 : 0.03)) video.currentTime = wantVideo;
    if (isPlaying && !holding && !resting) video.play().catch(() => undefined);
    else video.pause();

    const audioSrc = mediaUrl(projectDir, seg.audio);
    const wantVoice = local - seg.audioOffset;
    const voiceActive = !!seg.audio && !p.free && wantVoice >= 0 && wantVoice < (seg.audioDuration ?? 0);
    if (audioSrc && loaded.current.voice !== audioSrc) {
      voice.src = audioSrc;
      loaded.current.voice = audioSrc;
    }
    setLevel(voice, seg.muted || laneOff(timeline, "voice") ? 0 : Math.max(0, seg.volume)); // as the export: the picture dissolves, the sound does not fade
    if (voiceActive) {
      if (Math.abs(voice.currentTime - wantVoice) > (isPlaying ? 0.35 : 0.03)) voice.currentTime = wantVoice;
      if (isPlaying) voice.play().catch(() => undefined);
      else voice.pause();
    } else {
      voice.pause();
    }

    // The footage's own sound (set up by the pipeline when "keep its sound" was on) follows the
    // trimmed picture and stops while its last frame is held.
    const extraSrc = laneOff(timeline, "clips:sound") ? "" : mediaUrl(projectDir, seg.extraAudio);
    if (extraSrc && !holding) {
      if (loaded.current.extra !== extraSrc) {
        extra.src = extraSrc;
        loaded.current.extra = extraSrc;
      }
      extra.volume = Math.min(1, Math.max(0, seg.extraVolume ?? DEFAULT_EXTRA_VOLUME));
      if (Math.abs(extra.currentTime - wantVideo) > (isPlaying ? 0.35 : 0.03)) extra.currentTime = wantVideo;
      if (isPlaying) extra.play().catch(() => undefined);
      else extra.pause();
    } else {
      extra.pause();
    }

    const bed = laneOff(timeline, "music") ? null : timeline.music;
    const musicSrc = mediaUrl(projectDir, bed?.path);
    if (bed && musicSrc) {
      if (loaded.current.music !== musicSrc) {
        music.src = musicSrc;
        loaded.current.music = musicSrc;
      }
      music.volume = Math.min(1, Math.max(0, musicVolumeAt(bed, time)));
      const dur = bed.duration || music.duration;
      const wantMusic = dur && Number.isFinite(dur) ? time % dur : time;
      if (Math.abs(music.currentTime - wantMusic) > (isPlaying ? 0.6 : 0.05)) music.currentTime = wantMusic;
      if (isPlaying) music.play().catch(() => undefined);
      else music.pause();
    } else {
      music.pause();
    }
  };

  useEffect(() => {
    if (!playing) {
      sync(player.time, false);
      return;
    }
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const next = player.time + dt;
      if (next >= stateRef.current.total) {
        player.set({ time: stateRef.current.total, playing: false });
        return;
      }
      player.set({ time: next });
      sync(next, true);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      for (const el of soundEls.current.values()) el.pause();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing]);

  useEffect(() => {
    if (!player.playing) sync(player.time, false);
    const unsubscribe = player.subscribe(() => {
      if (!player.playing) sync(player.time, false);
    });
    return () => {
      unsubscribe();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [placed, timeline.music, timeline.sounds, timeline.hidden, timeline.off]);

  useEffect(() => {
    if (player.time > total) player.set({ time: total });
  }, [total]);

  useEffect(() => {
    const maps = [freeVoices.current, soundEls.current];
    return () => {
      for (const voices of maps) {
        for (const el of voices.values()) {
          el.pause();
          el.removeAttribute("src");
        }
        voices.clear();
      }
    };
  }, []);

  const toggle = () => {
    if (!placed.length) return;
    if (player.playing) player.set({ playing: false });
    else {
      if (player.time >= total - 0.05) player.set({ time: 0 });
      player.set({ playing: true });
    }
  };

  const full = useFullScreen();
  const { idle, wake } = useIdle(full);
  useEffect(() => () => void fullScreen.exit(), []);

  // The editor behind is out of sight: Tab or Enter must not reach its buttons.
  const fullButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!full) return;
    const hold = () => {
      const at = document.activeElement;
      if (at && at !== document.body && !at.closest('[data-idle], [role="menu"]')) fullButton.current?.focus();
    };
    hold();
    document.addEventListener("focusin", hold);
    return () => document.removeEventListener("focusin", hold);
  }, [full]);

  const openMenu = (e: React.MouseEvent) =>
    openContextMenu(e, [
      full
        ? { label: t`Exit full screen`, icon: Minimize2, kbd: "Esc", onSelect: () => void fullScreen.exit() }
        : { label: t`Full screen`, icon: Maximize, kbd: "F", onSelect: () => void fullScreen.enter() },
      !full && { label: large ? t`Normal size` : t`Larger video`, icon: large ? Minimize2 : Maximize2, onSelect: onToggleLarge },
    ]);

  const transport =
    "group/tool relative flex items-center justify-center w-8 h-8 rounded-lg text-zinc-600 dark:text-zinc-300 hover:bg-raised transition-colors";

  return (
    // Only classes change for full screen: a moved <video> would load again. z: the title bar's own, so page order puts this over it and under the menus.
    <div
      data-idle={idle}
      onPointerMove={full ? wake : undefined}
      onFocus={full ? wake : undefined}
      className={full ? `dark fixed inset-0 z-100000 flex flex-col bg-black ${idle ? "cursor-none" : ""}` : "flex flex-col min-h-0 flex-1"}
    >
      <div className={`flex-1 min-h-0 flex items-center justify-center ${full ? "" : "m-4"}`} style={{ containerType: "size" }} onContextMenu={openMenu}>
        <div
          className={`relative aspect-video bg-black overflow-hidden ${full ? "" : "rounded-xl shadow-sm ring-1 ring-black/10 dark:ring-white/10"}`}
          style={{ containerType: "size", width: "min(100cqw, 100cqh * 16 / 9)" }}
        >
          <ShiftedLayer texts={texts}>
            <video ref={videoRef} muted playsInline preload="auto" className="absolute inset-0 w-full h-full object-contain" />
            <video ref={fadeRef} muted playsInline preload="auto" className="absolute inset-0 w-full h-full object-contain pointer-events-none z-2" style={{ opacity: 0 }} />
            <PartCover placed={placed} walks={walks} projectDir={projectDir} />
            <LiveWalks
              key={projectDir}
              placed={placed}
              fades={fades}
              walks={walks}
              mapKey={settings.mapbox_api_key || import.meta.env.VITE_MAPBOX_TOKEN || ""}
              colorOf={colorOf}
              live={live}
              making={makingWalks}
              onNeed={onNeedWalk}
              onChange={() => sync(player.time, player.playing)}
            />
          </ShiftedLayer>
          {laneOff(timeline, "clips") && <div className="absolute inset-0 bg-black" />}
          <audio ref={voiceRef} preload="auto" crossOrigin="anonymous" />
          <audio ref={musicRef} preload="auto" />
          <audio ref={extraRef} preload="auto" />
          {!placed.length && (
            <div className="absolute inset-0 flex items-center justify-center text-[13px] text-zinc-500">
              {pageLayout ? t`This project is made in one go when you export it.` : listing || stage ? t`Generating` : t`Add a video to start`}
            </div>
          )}
          <OverlayLayer timeline={timeline} projectDir={projectDir} selection={full ? null : selection} onSelect={full ? nothing : onSelect} commit={commit} onCardEdit={onCardEdit} />
          <SubtitleOverlay cues={cues} cards={cardBoxes} />
          <TextOverlay texts={texts} covers={covers} projectDir={projectDir} />
        </div>
      </div>
      <div
        className={
          full
            ? `absolute inset-x-0 bottom-0 flex items-center justify-center gap-2 h-14 px-4 bg-black/70 transition-opacity ${idle ? "opacity-0" : ""}`
            : "flex flex-wrap items-center justify-center gap-2 min-h-10 px-3 shrink-0"
        }
      >
        {!full && <span className="flex-1" />}
        <button type="button" aria-label={t`Back to start`} onClick={() => player.set({ time: 0, playing: false })} className={transport}>
          <SkipBack className="w-4 h-4" />
          {!full && <Tip label={t`Back to start`} />}
        </button>
        <button
          type="button"
          aria-label={playing ? t`Pause` : t`Play`}
          onClick={toggle}
          className="group/tool relative flex items-center justify-center w-9 h-9 rounded-full bg-navi text-white hover:brightness-110 transition"
        >
          {playing ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
          {!full && <Tip label={playing ? t`Pause` : t`Play`} kbd="Space" />}
        </button>
        <Timecode total={total} />
        {full && <SeekBar total={total} />}
        {!full && (
          <button type="button" aria-label={large ? t`Normal size` : t`Larger video`} onClick={onToggleLarge} className={transport}>
            {large ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            <Tip label={large ? t`Normal size` : t`Larger video`} />
          </button>
        )}
        <div className={`flex items-center justify-end gap-2 ${full ? "" : "flex-1"}`}>
          {!full && selection?.type === "overlay" && timeline.overlays?.some((o) => o.id === selection.id && o.card) && ( // beside the transport, never over the picture the cards are dragged on
            <div className="w-48 shrink-0">
              <CardScopeSwitch className="w-full" />
            </div>
          )}
          <button
            ref={fullButton}
            type="button"
            onClick={() => void (full ? fullScreen.exit() : fullScreen.enter())}
            className="flex items-center gap-1.5 h-8 px-3 shrink-0 rounded-lg text-[13px] font-medium whitespace-nowrap text-zinc-700 dark:text-zinc-200 hover:bg-raised transition-colors"
          >
            {full ? <Minimize2 className="w-4 h-4" /> : <Maximize className="w-4 h-4" />}
            {full ? t`Exit full screen` : t`Full screen`}
          </button>
        </div>
      </div>
    </div>
  );
}
