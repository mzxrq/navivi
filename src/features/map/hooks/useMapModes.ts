import { useEffect, useRef, useState } from "react";
import type { RouteSegment, Waypoint } from "../../../types";
import type { AddType } from "../components/MapToolbar";

/** Which map tool is on (add, draw, erase, via points), and the window events that switch between them. */
export function useMapModes(
  waypoints: Waypoint[],
  routeSegments: RouteSegment[],
  activeWaypointId: string | null,
  setActiveWaypointId: (id: string | null) => void,
  fitToLeg: (wpId: string) => void,
) {
  const [isAddMode, setIsAddMode] = useState(false);
  const [isDrawMode, setIsDrawMode] = useState(false);
  const [isEraserMode, setIsEraserMode] = useState(false);
  const [isViaMode, setIsViaMode] = useState(false);
  const viaTargetWpIdRef = useRef<string | null>(null);
  const [addType, setAddType] = useState<AddType>("normal");
  const [selectedAnchor, setSelectedAnchor] = useState<number | null>(null);
  const drawTargetRef = useRef<string | null>(null);

  useEffect(() => {
    const handleEnterVia = ((e: CustomEvent) => {
      viaTargetWpIdRef.current = e.detail.wpId;
      setIsViaMode(true);
      setIsAddMode(false);
      setIsDrawMode(false);
      fitToLeg(e.detail.wpId);
    }) as EventListener;

    const handleExitVia = (() => {
      setIsViaMode(false);
      viaTargetWpIdRef.current = null;
    }) as EventListener;

    const handleEnterDraw = ((e: CustomEvent) => {
      if (isViaMode) window.dispatchEvent(new CustomEvent("exit-via-mode"));
      drawTargetRef.current = e.detail.wpId;
      setActiveWaypointId(e.detail.wpId);
      setIsAddMode(false);
      setIsDrawMode(true);
      fitToLeg(e.detail.wpId);
    }) as EventListener;

    window.addEventListener("enter-via-mode", handleEnterVia);
    window.addEventListener("exit-via-mode", handleExitVia);
    window.addEventListener("enter-draw-mode", handleEnterDraw);
    return () => {
      window.removeEventListener("enter-via-mode", handleEnterVia);
      window.removeEventListener("exit-via-mode", handleExitVia);
      window.removeEventListener("enter-draw-mode", handleEnterDraw);
    };
  }, [waypoints, routeSegments, isViaMode]);

  // Picking a different stop (map or list) opens its editor, so any tool steps back to Select.
  const previousActiveRef = useRef<string | null>(null);
  // Draw started from the toolbar (not the leg buttons) edits the stop that is selected at that moment.
  useEffect(() => {
    if (isDrawMode && activeWaypointId) drawTargetRef.current = activeWaypointId;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDrawMode]);
  useEffect(() => {
    const previous = previousActiveRef.current;
    previousActiveRef.current = activeWaypointId;
    if (!activeWaypointId || activeWaypointId === previous) return;
    if (isAddMode) setIsAddMode(false);
    if (isDrawMode && activeWaypointId !== drawTargetRef.current) setIsDrawMode(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWaypointId]);

  useEffect(() => {
    if (!isDrawMode) setIsEraserMode(false);
    window.dispatchEvent(
      new CustomEvent("select-anchor", { detail: { index: null } }),
    );
  }, [isDrawMode, activeWaypointId]);

  const activeAnchorIndexRef = useRef<number | null>(null);
  useEffect(() => {
    const handleSelectAnchor = ((e: CustomEvent) => {
      activeAnchorIndexRef.current = e.detail.index;
      setSelectedAnchor(e.detail.index);
    }) as EventListener;
    window.addEventListener("select-anchor", handleSelectAnchor);
    return () =>
      window.removeEventListener("select-anchor", handleSelectAnchor);
  }, []);

  // Exit via mode if active waypoint changes away
  useEffect(() => {
    if (isViaMode) {
      const onKey = (e: KeyboardEvent) => {
        if (e.key === "Escape") {
          setIsViaMode(false);
          viaTargetWpIdRef.current = null;
          window.dispatchEvent(new CustomEvent("exit-via-mode"));
        }
      };
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    }
  }, [isViaMode]);

  return {
    isAddMode, setIsAddMode, isDrawMode, setIsDrawMode, isEraserMode, setIsEraserMode, isViaMode, setIsViaMode,
    addType, setAddType, selectedAnchor, viaTargetWpIdRef, drawTargetRef, activeAnchorIndexRef,
  };
}
