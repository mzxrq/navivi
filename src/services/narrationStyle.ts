// A "narration-style" add-on's pack (style.json): one instruction line per language, and example lines for the Japanese prompt
// (a small model copies how its examples open, so they carry most of the tone).
export interface NarrationStyle {
  instruction?: { ja?: string; en?: string };
  examples?: { ja?: { arriving?: string[]; attraction?: string[] } };
}

// shortcut: one app-wide value the prompt builders read, set from Settings; pass it through every caller if a second source appears.
let active: NarrationStyle | undefined;

export const setNarrationStyle = (style: NarrationStyle | undefined) => {
  active = style;
};

export const narrationStyle = () => active;
