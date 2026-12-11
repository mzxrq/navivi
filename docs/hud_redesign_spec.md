# Broadcast HUD Redesign Specification — 友ヶ島と加太周辺

## 1. Objective & Constraints
Redesign the 1920×1080 transparent video overlay HUD for the **友ヶ島と加太周辺（日本遺産・葛城修験）** route guide video.

- **Target Resolution:** `1920px × 1080px` (`background: transparent`)
- **Primary Viewing Context:** Mobile phones in portrait mode (`375px` viewport width, ~`0.195×` scale). All text and numbers must remain immediately legible without zooming.
- **Safe Margins:** `inset: 44px 48px` (`32px 36px` for `telop` style).

### Strict Anti-Slop Design Rules (DO NOT VIOLATE)
- **NO** glassmorphism (`backdrop-filter: blur()`) or translucent/semi-transparent card backgrounds.
- **NO** gradients on cards or buttons.
- **NO** decorative background textures or traditional wave (*seigaiha*) patterns.
- **NO** English micro-labels or SaaS dashboard styling.
- **NO** thin or light font weights (`< 500`).
- **YES** to solid, opaque, high-contrast Japanese broadcast/transit signage plates with crisp borders and hard drop shadows.

---

## 2. Design Tokens (CSS Variables)

```css
:root {
  /* App Theme Color */
  --brand: #CC6256;
  --brand-dark: #A64A3F;

  /* Surfaces & Ink */
  --paper: #FAF8F5;
  --white: #FFFFFF;
  --sumi: #221D1B;
  --ink-muted: #5E5450;
  --divider: #DDD6CE;

  /* Shadows */
  --hud-shadow: 0 6px 0 rgba(28, 22, 20, 0.22);
  --hud-shadow-soft: 0 6px 16px rgba(28, 22, 20, 0.22);

  /* Map Pin Badge Colors (Preserve Authentic Map Coding) */
  --pin-main: #2463B8;   /* Numbered main stops (1–11) */
  --pin-detour: #38322F; /* Optional (+1..+6) or inaccessible (×) */
  --pin-goal: #6E4899;   /* Start / Goal (S / E) */

  /* Mobile Legibility Scale Factor (1.0 = Standard, 1.15 = Mobile Large [Default], 1.28 = XL) */
  --s: 1.15;

  /* Typography */
  --font-jp: 'Noto Sans JP', 'Hiragino Kaku Gothic ProN', 'BIZ UDPGothic', sans-serif;
}
```

---

## 3. Typography & Sizing (at 1920×1080)
Load **Noto Sans JP** weights `500`, `700`, `900` only. Always apply `font-variant-numeric: tabular-nums;` to all distances, times, and badge numbers.

| Element | Font Size | Weight | Notes |
| :--- | :--- | :--- | :--- |
| Spot Name (Scene 1 & 2) | `calc(64px * var(--s))` | `900` | `line-height: 1.12`, `letter-spacing: -0.02em`, `white-space: nowrap` |
| Spot Name (Scene 3) | `calc(68px * var(--s))` | `900` | `line-height: 1.12`, `letter-spacing: -0.02em` |
| Primary Metric Numbers | `calc(64px * var(--s))` | `900` | `line-height: 1.05`, `tabular-nums` |
| Metric Units (`km`, `m`, `時間`, `分`) | `calc(34px * var(--s))` | `700` | `margin: 0 6px 0 4px` |
| Metric Labels (`残り距離`, `所要時間`) | `calc(26px * var(--s))` | `700` | `color: var(--ink-muted)` |
| Eyebrow / Prev Stop (`つぎは`, `前の地点`) | `calc(26px * var(--s))` | `700` | `letter-spacing: 0.04em` |
| Pin Badge (Circle) | `calc(76px * var(--s))` | `900` | `font-size: calc(38px * var(--s))`, `border: 4px solid #FFFFFF` |
| Compass Circle | `calc(116px * var(--s))` | `900` | `font-size: calc(36px * var(--s))`, `background: var(--brand)` |

---

## 4. Visual Style Variations
Default to **Style 1 (`solid`)**. Support switching via `data-style="solid | signboard | telop"` if needed.

1. **`solid` (紅樺ソリッド — Default)**
   - Primary title/destination plates: `background: var(--brand)`, `color: #FFFFFF`.
   - Previous-stop sub-bar / `周回` tag: `background: var(--brand-dark)`, `color: #FFFFFF`.
   - Telemetry & summary cards: `background: var(--paper)`, `color: var(--sumi)`, `border-top: 10px solid var(--brand)`.
   - `border-radius: 6px`, `box-shadow: var(--hud-shadow)`.
2. **`signboard` (看板プレート)**
   - All cards: `background: var(--paper)`, `color: var(--sumi)`, `border: 2px solid var(--divider)`, `border-left: 14px solid var(--brand)`.
   - Eyebrow/sub-labels: `color: var(--brand)`.
   - Previous-stop bar: `background: #F0ECE5`.
3. **`telop` (放送テロップ)**
   - Sharp broadcast corners (`border-radius: 2px`), `box-shadow: 0 4px 0 rgba(28, 22, 20, 0.28)`.
   - Destination plate: `background: #FFFFFF`, `border-top: 8px solid var(--brand)`, `つぎは` inside a solid `var(--brand)` pill.
   - Previous-stop bar: `background: var(--sumi)`, `color: #FFFFFF`.
   - Telemetry cards: `background: #FFFFFF`, `border-bottom: 8px solid var(--brand)`.

---

## 5. Scene Layouts

### Scene 1: ルート案内 (Route Guidance)
- **Top-Left (`s1-dest`):**
  - Main row: Circular `pin-badge` + stacked `つぎは` eyebrow and Spot Name (`max-width: 960px`).
  - Bottom sub-bar (`s1-prev-bar`, hide if no previous stop): `前の地点` + mini circular badge (`38px`) + previous spot name.
- **Top-Right (`s1-top-right`, vertical stack, `gap: 20px`, `align-items: flex-end`):**
  - Remaining telemetry card (`s1-rem-card`): Flush left thumbnail (`calc(184px * var(--s))` wide) + `残り距離` cell + `残り時間` cell (separated by `2px solid var(--divider)`).
  - Circular compass (`compass`): `116px` circle in `var(--brand)` with `4px solid #FFFFFF` border, centered cardinal text (`北西`, `東`, etc.), and a rotating outer directional arrow (`transform: rotate(${deg}deg)`).
- **Bottom-Right (`s1-seg-card`):**
  - Two-column metric card: `区間距離` + `所要時間`.

### Scene 2: 全体マップ (Route Overview)
- **Top-Left (`s2-course-card`):**
  - Left tag block (`周回`, `40px` weight `900`) + right body (`友ヶ島と加太周辺` `64px` + `発着：加太駅` `28px`).
- **Top-Right (`s2-transport-card`):**
  - Two rows separated by `2px solid var(--divider)`:
    - Row 1: Walk icon + `徒歩` + `8.7 km` + `3時間24分`
    - Row 2: Ferry icon + `フェリー` + `15.3 km` + `40分`
- **Bottom-Left (`s2-notice-card`):**
  - `background: var(--paper)`, `border-left: 12px solid var(--brand)`, `max-width: 780px`.
  - Title (`30px`, `var(--brand)`): `追加の見どころ` (or `許可が必要です` / `訪問できない場所` depending on state).
  - Body (`26px`, `var(--sumi)`): Short 2-line explanation.
- **Bottom-Right (`s1-seg-card`):**
  - Total summary card: `合計距離` (`24.0 km`) + `合計時間` (`4時間04分`).

### Scene 3: スポット映像 (Spot Footage Overlay)
- **Top-Left** (configurable to **Bottom-Left**):
  - Single compact banner (`s3-banner`): Circular `pin-badge` + optional sub-label (`日本遺産・葛城修験`, `24px`, hidden by default) + Spot Name (`68px`, weight `900`).

---

## 6. Data Schema (For Dynamic Video Rendering)

```ts
export interface WaypointHudData {
  id: string;              // e.g. "4", "+6", "×", "E"
  name: string;            // e.g. "友ヶ島野奈浦桟橋"
  type: 'main' | 'detour' | 'goal';
  prevId?: string | null;  // e.g. "3"
  prevName?: string;       // e.g. "加太港"
  prevType?: 'main' | 'detour' | 'goal' | null;
  remDist: string;         // e.g. "17.8"
  remUnit: 'km' | 'm';
  remH: string;            // e.g. "3" (omit hours if "0")
  remM: string;            // e.g. "03"
  segDist: string;         // e.g. "7.7"
  segUnit: 'km' | 'm';
  segM: string;            // e.g. "20"
  compass: string;         // e.g. "北西"
  deg: number;             // 0 = North, 90 = East, 180 = South, 270 = West
  thumbUrl?: string;       // Spot preview image URL
}
```