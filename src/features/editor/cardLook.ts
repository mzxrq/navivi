import { db } from "../../services/db";

export type CardLookName = "solid" | "glass" | "minimal" | "bold";
export type Corners = "square" | "rounded" | "pill";
export type CardLook = {
  look: CardLookName;
  card?: string;
  text?: string;
  corners?: Corners;
  next?: { heading?: boolean; previous?: boolean; number?: boolean };
};

export const FACTORY_LOOK: CardLook = { look: "solid", corners: "rounded" };
export const MY_LOOK_KEY = "my_card_look";

const LOOKS: readonly string[] = ["solid", "glass", "minimal", "bold"];
const CORNERS: readonly string[] = ["square", "rounded", "pill"];
const HEX = /^#[0-9a-fA-F]{6}$/;
const NEXT_KEYS = ["heading", "previous", "number"] as const;

/** The look in `hud.cards`, read field by field like Python's `read_look`; missing or bad means Bold. */
export function lookOf(hud: Record<string, unknown> | undefined): CardLook {
  const raw = hud?.cards;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return { look: "bold" };
  const c = raw as Record<string, unknown>;
  const out: CardLook = { look: typeof c.look === "string" && LOOKS.includes(c.look) ? (c.look as CardLookName) : "bold" };
  if (typeof c.card === "string" && HEX.test(c.card)) out.card = c.card;
  if (typeof c.text === "string" && HEX.test(c.text)) out.text = c.text;
  if (typeof c.corners === "string" && CORNERS.includes(c.corners)) out.corners = c.corners as Corners;
  if (c.next && typeof c.next === "object" && !Array.isArray(c.next)) {
    const n = c.next as Record<string, unknown>;
    const next: NonNullable<CardLook["next"]> = {};
    for (const k of NEXT_KEYS) if (typeof n[k] === "boolean") next[k] = n[k];
    out.next = next;
  }
  return out;
}

export const loadMyLook = async (): Promise<CardLook | null> => {
  const saved = await db.appSettings.get<unknown>(MY_LOOK_KEY);
  return saved ? lookOf({ cards: saved }) : null;
};

export const saveMyLook = async (look: CardLook): Promise<void> => {
  await db.appSettings.set(MY_LOOK_KEY, look);
};

/** What a brand-new project starts with: the saved "my look", else the factory look. */
export async function newProjectLook(): Promise<CardLook> {
  try {
    return (await loadMyLook()) ?? FACTORY_LOOK;
  } catch {
    return FACTORY_LOOK;
  }
}
