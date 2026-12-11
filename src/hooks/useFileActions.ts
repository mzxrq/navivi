import { docsDir } from "../utils/docsDir";
import { LatLon, legAlongTrack, legElevations, stopsAlongTrack, tidyPlaceName, TrackStop } from "../utils/gpxTrack";
import { announceVcRuntimeMissing, isVcRuntimeMissing } from "../services/setup";
import { useWorkspace } from "./useWorkspace";
import { useUI } from "./useUI";
import { open } from "@tauri-apps/plugin-dialog";
import { join } from "@tauri-apps/api/path";
import { readTextFile, readFile, readDir, mkdir, writeFile } from "@tauri-apps/plugin-fs";
import { fileSystem } from "../config/constants";
import { PHOTO_EXTENSIONS, isHeic, isPhoto, preparePhotos } from "../services/imageImport";
import * as exifr from "exifr";
import { t } from "@lingui/core/macro";
import { placeNameOf } from "../utils/placeName";
import { SOURCE_EXTENSIONS, isSupportedDocument, readSource } from "../services/assistant/sources";
import { call } from "../services/backend";

export function useFileActions() {
  const { setRoutePoints, setWaypoints, setIsDirty } = useWorkspace();
  const { showToast, setAutoDirectorData, currentView } = useUI();

  // Imports add to the open project: without one (Project Manager) they would land in an invisible workspace.
  const needsProject = () => {
    if (currentView === "editor") return false;
    showToast(t`Open or create a project first, then import into it.`, "warning");
    return true;
  };

  const handleDroppedFiles = async (paths: string[]) => {
    try {
      const allFiles = [];
      for (const path of paths) {
        if (path.toLowerCase().endsWith(".json") || path.toLowerCase().endsWith(".navivi")) {
          // This should be handled by caller
          continue;
        }

        try {
          const stats = await readDir(path);
          for (const file of stats) {
            if (file.name && isPhoto(file.name)) {
              allFiles.push(path + "/" + file.name); // Assuming unix style or we can let tauri path API handle it, but for simplicity
            }
          }
        } catch {
          // Not a directory
          allFiles.push(path);
        }
      }

      // iPhone photos (HEIC) become JPEGs first, so the rest of the import only ever sees formats it can read.
      let files: string[] = allFiles;
      const heicCount = allFiles.filter(isHeic).length;
      if (heicCount > 0) {
        showToast(heicCount === 1 ? t`Converting 1 iPhone photo...` : t`Converting ${heicCount} iPhone photos...`, "info");
        try {
          const prepared = await preparePhotos(allFiles);
          files = prepared.paths;
          const failed = prepared.failed.length;
          if (failed > 0) showToast(failed === 1 ? t`1 photo could not be converted and was skipped.` : t`${failed} photos could not be converted and were skipped.`, "warning");
        } catch (e: any) {
          showToast(e?.message ?? t`Could not convert the iPhone photos.`, "error");
          files = allFiles.filter((p) => !isHeic(p));
        }
      }

      let imageCount = 0;
      const photoPoints = [];
      for (const path of files) {
        if (isPhoto(path)) {
          imageCount++;
          try {
            const buffer = await readFile(path);
            const exifData = await exifr.parse(buffer);
            if (exifData?.latitude && exifData?.longitude) {
              photoPoints.push({
                lat: exifData.latitude,
                lng: exifData.longitude,
                date: exifData.DateTimeOriginal || new Date(),
                path,
              });
            }
          } catch (e) {
            console.warn("Failed to parse EXIF for", path, e);
          }
        } else if (path.toLowerCase().endsWith(".gpx")) {
          await importRouteFile(path);
          return;
        } else if (isSupportedDocument(path)) {
          await importDocument(path);
          return;
        }
      }

      if (imageCount > 0 && photoPoints.length === 0) {
        showToast(t`None of these photos has a location. Photos saved from websites or chat apps usually don't.`, "warning");
        return;
      }

      if (photoPoints.length > 0) {
        // Sort chronologically
        photoPoints.sort((a, b) => a.date.getTime() - b.date.getTime());

        const newWaypoints: any[] = [];
        for (const pt of photoPoints) {
          const newId = Math.random().toString(36).substring(7);
          let placeName = `Photo ${pt.date.toLocaleTimeString()}`;
          try {
            const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${pt.lat}&lon=${pt.lng}`);
            const data = await res.json();
            placeName = placeNameOf(data, placeName);
          } catch { }

          newWaypoints.push({
            id: newId,
            lat: pt.lat,
            lng: pt.lng,
            name: placeName,
            images: [pt.path],
            imagePans: ["none"],
            arrivingNarration: "",
            routeMode: "driving",
            timestamp: pt.date.toISOString(),
          });
        }
        setWaypoints((current) => [...current, ...newWaypoints]);
        setIsDirty(true);
        showToast(t`Imported ${photoPoints.length} photos and generated route.`, "success");
        const skipped = imageCount - photoPoints.length;
        if (skipped > 0) showToast(t`${skipped} photos without a location were skipped.`, "info");
      }

    } catch (e) {
      console.error(e);
      showToast(t`Failed to process dropped files`, "error");
    }
  };

  // The window keeps HTML5 drag and drop for the map markers, so dropped files arrive as File objects without a path.
  // They are written under Documents/Navivi/Imports first and then go through the same import as a chosen file.
  const handleDroppedBrowserFiles = async (files: File[]) => {
    const supported = /\.(jpe?g|png|heic|heif|gpx|txt|md|markdown|csv|pdf|docx)$/i;
    const usable = files.filter((f) => supported.test(f.name));
    const skipped = files.length - usable.length;
    if (skipped > 0) showToast(skipped === 1 ? t`1 file was skipped: only photos, GPX files and documents can be dropped here.` : t`${skipped} files were skipped: only photos, GPX files and documents can be dropped here.`, "warning");
    if (usable.length === 0) return;
    try {
      const dir = await join(await docsDir(), fileSystem.rootFolder, "Imports", String(Date.now()));
      await mkdir(dir, { recursive: true });
      const paths: string[] = [];
      for (const [i, file] of usable.entries()) {
        // A folder per file: two dropped DSC_0001.JPG must not overwrite each other. The name stays the file's own.
        const sub = await join(dir, String(i + 1));
        await mkdir(sub, { recursive: true });
        const dest = await join(sub, file.name.replace(/[<>:"|?*]/g, "_"));
        await writeFile(dest, new Uint8Array(await file.arrayBuffer()));
        paths.push(dest);
      }
      await handleDroppedFiles(paths);
    } catch (e) {
      console.error(e);
      showToast(t`Failed to process dropped files`, "error");
    }
  };

  const importDocument = async (filePath?: string) => {
    if (needsProject()) return;
    try {
      const selectedPath = filePath || await open({
        multiple: false,
        filters: [{ name: t`Documents`, extensions: [...SOURCE_EXTENSIONS] }],
      });
      if (!selectedPath || typeof selectedPath !== "string") return;
      showToast(t`Reading the document...`, "info");
      const source = await readSource(selectedPath);
      setAutoDirectorData({ state: "processing", content: source.text, title: t`Import document`, fileName: source.name });
    } catch (e: any) {
      console.error(e);
      showToast(e?.message ?? t`Could not read the document.`, "error");
    }
  };

  const importRouteFile = async (filePath?: string) => {
    if (needsProject()) return;
    try {
      const selectedPath = filePath || await open({
        multiple: false,
        filters: [{ name: t`GPS/Text Files`, extensions: ["gpx", "fit", "tcx", "kml", "txt", "md"] }],
      });

      if (typeof selectedPath !== "string") return;
      
      if (selectedPath.toLowerCase().endsWith(".txt") || selectedPath.toLowerCase().endsWith(".md")) {
        const fileContent = await readTextFile(selectedPath);
        setAutoDirectorData({ state: "processing", content: fileContent, title: t`Import document`, fileName: selectedPath.split(/[\\/]/).pop() });
        return;
      }

      let fileContent = "";

      if (selectedPath.toLowerCase().endsWith(".gpx")) {
        fileContent = await readTextFile(selectedPath);
      } else {
        showToast(t`Converting GPS file format...`, "info");
        let inputFormat = "auto";
        if (selectedPath.toLowerCase().endsWith(".tcx")) inputFormat = "gtrnctr";
        else if (selectedPath.toLowerCase().endsWith(".fit")) inputFormat = "garmin_fit";
        else if (selectedPath.toLowerCase().endsWith(".kml")) inputFormat = "kml";
        
        fileContent = await call("convert_gps_to_gpx", {
           inputPath: selectedPath,
           inputFormat
        }).catch((e) => {
          if (isVcRuntimeMissing(e)) announceVcRuntimeMissing();
          throw e;
        });
      }

      const parser = new DOMParser();
      const xmlDoc = parser.parseFromString(fileContent, "text/xml");
      if (xmlDoc.getElementsByTagName("parsererror").length > 0) throw new Error("The file is not valid GPX.");
      let dropped = 0;
      const onEarth = (lat: number, lon: number) => {
        const ok = Math.abs(lat) <= 90 && Math.abs(lon) <= 180; // false for NaN too
        if (!ok) dropped++;
        return ok;
      };
      let trackPoints = xmlDoc.getElementsByTagName("trkpt");
      if (trackPoints.length === 0) trackPoints = xmlDoc.getElementsByTagName("rtept");
      const points: number[][] = [];

      for (let i = 0; i < trackPoints.length; i++) {
        const latAttr = trackPoints[i].getAttribute("lat");
        const lonAttr = trackPoints[i].getAttribute("lon");
        if (latAttr === null || lonAttr === null) continue;
        const lat = Number.parseFloat(latAttr);
        const lon = Number.parseFloat(lonAttr);

        let ele: number | undefined = undefined;
        const eleNode = trackPoints[i].getElementsByTagName("ele")[0];
        if (eleNode && eleNode.textContent) {
          const parsedEle = Number.parseFloat(eleNode.textContent);
          if (Number.isFinite(parsedEle)) {
            ele = parsedEle;
          }
        }

        if (onEarth(lat, lon)) {
          if (ele !== undefined) {
            points.push([lat, lon, ele]);
          } else {
            points.push([lat, lon]);
          }
        }
      }

      setRoutePoints(points); // Draw the solid route on the map

      // --- WAYPOINT EXTRACTION ---
      showToast(t`Extracting waypoints from GPS data...`, "info");
      const wptNodes = xmlDoc.getElementsByTagName("wpt");
      const parsedWpts: any[] = [];

      for (let i = 0; i < wptNodes.length; i++) {
        const latAttr = wptNodes[i].getAttribute("lat");
        const lonAttr = wptNodes[i].getAttribute("lon");
        if (!latAttr || !lonAttr) continue;
        const lat = parseFloat(latAttr);
        const lon = parseFloat(lonAttr);
        const name = wptNodes[i].getElementsByTagName("name")[0]?.textContent || "";
        if (onEarth(lat, lon)) {
          parsedWpts.push({ lat, lon, name });
        }
      }

      const track = points.map((p): LatLon => [p[0], p[1]]);
      const sampled = (): { lat: number; lon: number; name: string }[] =>
        [0, 0.25, 0.5, 0.75, 1].map((f) => {
          const [lat, lon] = track[Math.round(f * (track.length - 1))];
          return { lat, lon, name: "" };
        });

      // Stops sit along the recorded track (named GPX waypoints, plus its start and end), and each leg between
      // two stops follows the recorded points instead of being routed again.
      const stops: TrackStop[] =
        track.length > 1
          ? stopsAlongTrack(track, parsedWpts.length > 0 ? parsedWpts : sampled())
          : parsedWpts.map((w) => ({ lat: w.lat, lng: w.lon, name: w.name, index: -1 }));

      let lookedUp = 0;
      for (let i = 0; i < stops.length; i++) {
        if (stops[i].name) {
          stops[i].name = tidyPlaceName(stops[i].name);
          continue;
        }
        const fallback = i === 0 ? t`Start` : i === stops.length - 1 ? t`End` : t`Stop ${i + 1}`;
        try {
          if (lookedUp++ > 0) await new Promise((res) => setTimeout(res, 1100)); // Rate limit OSM
          const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${stops[i].lat}&lon=${stops[i].lng}`);
          const data = await res.json();
          stops[i].name = placeNameOf(data, fallback);
        } catch {
          stops[i].name = fallback;
        }
      }

      const newNaviviWaypoints: any[] = stops.map((stop, i) => {
        const inner = stops[i + 1] ? legAlongTrack(points, stop, stops[i + 1]) : null;
        const ele = inner ? legElevations(inner, points[stop.index]?.[2], points[stops[i + 1].index]?.[2]) : null;
        return {
          id: crypto.randomUUID(),
          lat: stop.lat,
          lng: stop.lng,
          name: stop.name,
          images: [],
          imagePans: [],
          arrivingNarration: "",
          routeMode: inner ? "draw" : "driving",
          customRoute: inner ? inner.map((p): LatLon => [p[0], p[1]]) : undefined,
          customRouteEle: ele ?? undefined,
        };
      });

      if (newNaviviWaypoints.length === 0) throw new Error("The file has no usable points.");
      if (dropped > 0) showToast(t`Points with impossible coordinates were skipped: ${dropped}`, "warning");
      if (newNaviviWaypoints.length > 0) {
        setWaypoints((current) => [...current, ...newNaviviWaypoints]);
        setIsDirty(true);
      }

      showToast(t`Imported ${newNaviviWaypoints.length} waypoints successfully`, "success");
    } catch (error) {
      console.error("Failed to import route:", error);
      // A refused desktop command (GPSBabel missing, say) is a plain string that says why.
      showToast(typeof error === "string" ? error : t`Failed to parse file`, "error");
    }
  };

  const importPhotos = async () => {
    if (needsProject()) return;
    try {
      const selected = await open({
        multiple: true,
        filters: [{ name: t`Photos & Images`, extensions: PHOTO_EXTENSIONS }],
      });

      if (selected) {
        const paths = Array.isArray(selected) ? selected : [selected];
        if (paths.length > 0) {
          await handleDroppedFiles(paths);
        }
      }
    } catch (error) {
      console.error("Failed to select photos:", error);
      showToast(t`Failed to open file dialog`, "error");
    }
  };

  return { importRouteFile, importDocument, handleDroppedFiles, handleDroppedBrowserFiles, importPhotos };
}
