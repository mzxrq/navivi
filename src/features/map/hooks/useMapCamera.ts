import type { RefObject } from "react";
import { useEffect, useRef } from "react";
import type { MapRef } from "react-map-gl/mapbox";
import type { ProjectMetadata, RouteSegment, Waypoint } from "../../../types";
import { legEnds } from "../../../utils/courses";

/** Where the map looks by itself: the project's stops, a focused stop, a leg being edited. The camera stays uncontrolled. */
export function useMapCamera(
  mapRef: RefObject<MapRef | null>,
  isMapLoaded: boolean,
  waypoints: Waypoint[],
  routeSegments: RouteSegment[],
  metadata: ProjectMetadata,
) {
  const fitToWaypoints = (map: mapboxgl.Map) => {
    if (waypoints.length === 0) return;
    const lngs = waypoints.map((wp) => wp.lng);
    const lats = waypoints.map((wp) => wp.lat);
    const [minLng, maxLng, minLat, maxLat] = [Math.min(...lngs), Math.max(...lngs), Math.min(...lats), Math.max(...lats)];
    if (minLng === maxLng && minLat === maxLat) map.flyTo({ center: [minLng, minLat], zoom: 14, duration: 1000 });
    else map.fitBounds([[minLng, minLat], [maxLng, maxLat]], { padding: { top: 120, bottom: 80, left: 80, right: 80 }, duration: 1000 });
  };

  // The map starts at the project's start point; opening a project (or the stops arriving a moment after the map mounts)
  // must still bring its stops into view. Only the few seconds after the project changes count, so a first click on a
  // blank map does not make it jump.
  const projectKey = `${metadata.project_id}|${metadata.directory_path}`;
  const fitWindow = useRef<{ key: string; until: number }>({ key: "", until: 0 });
  if (fitWindow.current.key !== projectKey) fitWindow.current = { key: projectKey, until: Date.now() + 4000 };
  useEffect(() => {
    if (waypoints.length === 0 || Date.now() > fitWindow.current.until) return;
    const map = mapRef.current?.getMap();
    if (!map) return;
    fitWindow.current.until = 0;
    fitToWaypoints(map);
  }, [waypoints, projectKey, isMapLoaded]);

  useEffect(() => {
    const handleFocus = ((e: CustomEvent) => {
      const wp = waypoints.find((w) => w.id === e.detail.wpId);
      const map = mapRef.current?.getMap();
      if (!wp || !map) return;
      map.flyTo({
        center: [wp.lng, wp.lat],
        zoom: Math.max(map.getZoom(), 15),
        duration: 800,
      });
    }) as EventListener;
    window.addEventListener("focus-waypoint", handleFocus);
    return () => window.removeEventListener("focus-waypoint", handleFocus);
  }, [waypoints]);

  const fitToLeg = (wpId: string) => {
    const legs = legEnds(waypoints);
    const wpIndex = legs.findIndex(([from]) => from.id === wpId);
    if (wpIndex === -1) return;
    const [wp, nextWp] = legs[wpIndex];
    const map = mapRef.current;
    if (!map) return;

    const extra = [...(wp.viaPoints || []), ...(wp.customRoute || [])];
    let lats = [wp.lat, nextWp.lat, ...extra.map((v) => v[0])];
    let lngs = [wp.lng, nextWp.lng, ...extra.map((v) => v[1])];
    if (routeSegments[wpIndex]?.positions?.length) {
      lats = [...lats, ...routeSegments[wpIndex].positions.map((p) => p[0])];
      lngs = [...lngs, ...routeSegments[wpIndex].positions.map((p) => p[1])];
    }
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLng = Math.min(...lngs);
    const maxLng = Math.max(...lngs);

    setTimeout(() => {
      try {
        if (minLng === maxLng && minLat === maxLat) {
          map
            .getMap()
            .flyTo({ center: [minLng, minLat], zoom: 15, duration: 800 });
        } else {
          map.getMap().fitBounds(
            [
              [minLng, minLat],
              [maxLng, maxLat],
            ],
            {
              padding: { top: 170, bottom: 80, left: 80, right: 80 },
              duration: 800,
            },
          );
        }
      } catch (e) {
        console.error("[Navivi] Failed to fitBounds:", e);
      }
    }, 150);
  };

  return { fitToWaypoints, fitToLeg };
}
