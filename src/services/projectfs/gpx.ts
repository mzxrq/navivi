// The GPX file written for the Python reader.
import { appConfig } from "../../config/constants";

const xmlText = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

// Haversine distance calculator
function calculateDistance(pos1: [number, number], pos2: [number, number]) {
  const R = 6371e3;
  const dLat = (pos2[0] - pos1[0]) * (Math.PI / 180);
  const dLon = (pos2[1] - pos1[1]) * (Math.PI / 180);
  const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(pos1[0] * (Math.PI / 180)) * Math.cos(pos2[0] * (Math.PI / 180)) *
    Math.sin(dLon / 2) * Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

export const SUB_TRACK = "raw_track_sub.gpx";

// A GPX file in the shape GPSBabel / the Python reader expect: the stops as <wpt>, the legs joined into one <trkseg>.
export function trackGpx(name: string, stops: { lat: number; lng: number; name?: string }[], segments: { positions: [number, number][]; mode?: string }[], legEle: (number[] | null)[]): string {
  const lines: string[] = [
    `<?xml version="1.0" encoding="UTF-8"?>`,
    `<gpx version="1.1" creator="${appConfig.name}" xmlns="http://www.topografix.com/GPX/1/1">`,
    `  <time>${new Date().toISOString()}</time>`,
  ];
  for (const wp of stops) {
    lines.push(` <wpt lat="${wp.lat}" lon="${wp.lng}">`, `   <name>${xmlText(wp.name || "Navivi Stop")}</name>`, ` </wpt>`);
  }
  lines.push(`  <trk>\n    <name>${xmlText(name)}</name>\n    <trkseg>`);
  let currentTime = new Date();
  let lastPos: [number, number] | null = null;
  segments.forEach((segment, segIndex) => {
    // Rough speed estimates: 15 m/s (~54 km/h) for driving, 1.4 m/s (~5 km/h) for walking
    const speedMs = segment.mode === "walking" || segment.mode === "direct" || segment.mode === "draw" ? 1.4 : 15.0;
    segment.positions.forEach((pos, posIndex) => {
      const dist = lastPos ? calculateDistance(lastPos, pos) : 0;
      currentTime = new Date(currentTime.getTime() + (dist / speedMs) * 1000);
      lines.push(
        `      <trkpt lat="${pos[0]}" lon="${pos[1]}">`,
        `        <ele>${(legEle[segIndex]?.[posIndex] ?? 35).toFixed(1)}</ele>`, // 35 = no elevation known
        `        <time>${currentTime.toISOString()}</time>`,
        `        <speed>${speedMs.toFixed(6)}</speed>`,
        `        <fix>3d</fix>`,
        `        <sat>8</sat>`,
        `        <hdop>1.0</hdop>`,
        `      </trkpt>`,
      );
      lastPos = pos;
    });
  });
  lines.push(`    </trkseg>\n  </trk>\n</gpx>`);
  return lines.join("\n");
}

