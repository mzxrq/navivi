import { t } from "@lingui/core/macro";
import { formatSize } from "../../../utils/formatSize";
import type { ProjectStats } from "../../../hooks/useProjectStats";

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 31536000],
  ["month", 2592000],
  ["week", 604800],
  ["day", 86400],
  ["hour", 3600],
  ["minute", 60],
];

/** "2 hours ago" plus the full date for a tooltip; empty for a value that is not a date. */
export function formatOpened(value: string | number, locale: string, now = Date.now()) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return { relative: "", full: "" };
  const full = date.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });
  const diffSeconds = (date.getTime() - now) / 1000;
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  for (const [unit, seconds] of UNITS) {
    if (Math.abs(diffSeconds) >= seconds) return { relative: rtf.format(Math.round(diffSeconds / seconds), unit), full };
  }
  return { relative: rtf.format(0, "minute"), full };
}

export const stopsLabel = (stops: number) => (stops === 1 ? t`1 stop` : t`${stops} stops`);

/** "6 stops · 20 MB", only the parts the app already knows. */
export function statsLine(s: ProjectStats | undefined, withSize = true): string {
  if (!s) return "";
  return [s.stops === undefined ? null : stopsLabel(s.stops), withSize && s.bytes !== undefined ? formatSize(s.bytes) : null].filter(Boolean).join(" · ");
}
