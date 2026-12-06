"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { LngLatBounds, Map as MLMapCtor, setWorkerUrl, type GeoJSONSource, type Map as MLMap } from "maplibre-gl";
import { createPortal } from "react-dom";
import { useStore } from "@/lib/store";
import { bandIndex, bandOf, cssVar, fmt, levelIndex } from "@/lib/risk";
import type { Hazard } from "@/lib/types";
import { buildStyle, RADAR_FRAMES } from "./map-style";
import { HubChip } from "./hub-chip";

setWorkerUrl("/maplibre/maplibre-gl-worker.mjs"); // see scripts/copy-maplibre-worker.mjs

const HOME = { center: [-96.5, 38.2] as [number, number], zoom: 3.15 };

export function StormMap() {
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MLMap | null>(null); // for effects
  const [shown, setShown] = useState<{ map: MLMap; host: HTMLElement } | null>(null); // for render (chips)
  const [ready, setReady] = useState(0); // bumps after each style (re)load
  const [, setFrameTick] = useState(0); // re-render chips while the camera moves

  const theme = useStore((s) => s.theme);
  const lang = useStore((s) => s.lang);
  const lens = useStore((s) => s.lens);
  const hazard = useStore((s) => s.hazard);
  const strategic = useStore((s) => s.strategic);
  const operational = useStore((s) => s.operational);
  const highlighted = useStore((s) => s.highlighted);
  const hovered = useStore((s) => s.hovered);
  const focusTick = useStore((s) => s.focusTick);
  const layers = useStore((s) => s.layers);
  const radarFrame = useStore((s) => s.radarFrame);
  const radarPlaying = useStore((s) => s.radarPlaying);
  const tracks = useStore((s) => s.tracks);

  // ---- hub features: the value shown follows the lens and hazard the user (or the agent) chose
  const hubs = useMemo(() => {
    if (!strategic) return [];
    return strategic.hubs.map((h) => {
      const op = operational?.hubs[h.hub.id];
      const value =
        lens === "operational"
          ? (op?.score ?? 0)
          : hazard === "COMPOSITE"
            ? h.composite
            : h.hazards[hazard as Hazard]?.score ?? null;
      const tier = lens === "operational" ? levelIndex(op?.level) : bandIndex(bandOf(value));
      return { id: h.hub.id, name: lang === "he" ? h.hub.name_he : h.hub.name_en, lon: h.hub.lon, lat: h.hub.lat,
               value, tier, level: op?.level ?? "normal" };
    });
  }, [strategic, operational, lens, hazard, lang]);

  // the theme the basemap was last built with (Strict Mode runs effects twice on mount)
  const styledTheme = useRef(theme);

  // ---- create the map once
  useEffect(() => {
    if (!el.current) return;
    const map = new MLMapCtor({
      container: el.current,
      style: buildStyle(styledTheme.current),
      center: HOME.center,
      zoom: HOME.zoom,
      minZoom: 1.6,
      maxZoom: 9,
      attributionControl: { compact: true },
      fadeDuration: 0,
    });
    mapRef.current = map;
    map.on("style.load", () => {
      setReady((n) => n + 1);
      setShown((cur) => (cur?.map === map ? cur : { map, host: map.getContainer() }));
    });
    map.on("move", () => setFrameTick((n) => n + 1));
    return () => {
      setShown(null);
      map.remove();
    };
  }, []);

  // ---- theme switch: restyle the basemap, then hub layers are re-added on style.load
  useEffect(() => {
    if (styledTheme.current === theme) return;
    styledTheme.current = theme;
    mapRef.current?.setStyle(buildStyle(theme));
  }, [theme]);

  // ---- hub layers (colours resolved from the theme tokens: MapLibre can't read CSS variables)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || map.getLayer("hub-dot")) return;
    const ramp = (lensVal: string) =>
      lensVal === "operational"
        ? ["var(--faint)", "var(--warn)", "var(--risk-4)", "var(--destructive)"]
        : ["--risk-1", "--risk-2", "--risk-3", "--risk-4", "--risk-5"].map((v) => `var(${v})`);
    void ramp;
    const halo = cssVar("--background");
    map.addLayer({
      id: "hub-glow",
      type: "circle",
      source: "hubs",
      paint: {
        "circle-radius": ["*", ["get", "r"], 2.6],
        "circle-color": ["get", "color"],
        "circle-blur": 1,
        "circle-opacity": theme === "dark" ? 0.45 : 0.3,
      },
    });
    map.addLayer({
      id: "hub-ring",
      type: "circle",
      source: "hubs",
      filter: ["==", ["get", "hl"], 1],
      paint: {
        "circle-radius": ["+", ["get", "r"], 7],
        "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": cssVar("--iris"),
        "circle-stroke-width": 2,
      },
    });
    map.addLayer({
      id: "hub-pulse",
      type: "circle",
      source: "hubs",
      filter: [">=", ["get", "op"], 2],
      paint: {
        "circle-radius": ["get", "r"],
        "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": cssVar("--destructive"),
        "circle-stroke-width": 1.5,
        "circle-stroke-opacity": 0.8,
      },
    });
    map.addLayer({
      id: "hub-dot",
      type: "circle",
      source: "hubs",
      paint: {
        "circle-radius": ["get", "r"],
        "circle-color": ["get", "color"],
        "circle-stroke-color": halo,
        "circle-stroke-width": 1.5,
      },
    });
    map.on("mouseenter", "hub-dot", (e) => {
      map.getCanvas().style.cursor = "pointer";
      useStore.getState().setHovered((e.features?.[0]?.properties?.id as string) ?? null);
    });
    map.on("mouseleave", "hub-dot", () => {
      map.getCanvas().style.cursor = "";
      useStore.getState().setHovered(null);
    });
    map.on("click", "hub-dot", (e) => {
      const id = e.features?.[0]?.properties?.id as string | undefined;
      if (id) useStore.getState().setOpenHub(id);
    });
  }, [ready, theme]);

  // ---- push hub data
  useEffect(() => {
    const map = mapRef.current;
    const src = map?.getSource("hubs") as GeoJSONSource | undefined;
    if (!map || !src) return;
    const riskColors = [1, 2, 3, 4, 5].map((i) => cssVar(`--risk-${i}`));
    const opColors = [cssVar("--faint"), cssVar("--warn"), cssVar("--risk-4"), cssVar("--destructive")];
    const hl = new Set(highlighted);
    src.setData({
      type: "FeatureCollection",
      features: hubs.map((h) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [h.lon, h.lat] },
        properties: {
          id: h.id,
          color: h.tier < 0 ? cssVar("--faint") : lens === "operational" ? opColors[h.tier] : riskColors[h.tier],
          r: lens === "operational" ? 4 + h.tier * 2.2 : 3.5 + ((h.value ?? 0) / 100) * 7,
          hl: hl.has(h.id) ? 1 : 0,
          op: levelIndex(h.level),
        },
      })),
    });
  }, [hubs, highlighted, ready, theme, lens]);

  // ---- storm tracks (drill-down from a storm-record card)
  useEffect(() => {
    const map = mapRef.current;
    const src = map?.getSource("tracks") as GeoJSONSource | undefined;
    if (!map || !src) return;
    const hur = cssVar("--risk-4");
    const ts = cssVar("--cyan");
    src.setData({
      type: "FeatureCollection",
      features: (tracks?.geojson.features ?? [])
        .filter((f) => f.properties?.ts_force)
        .map((f) => ({
          ...f,
          properties: { ...f.properties, color: f.properties?.hurricane_force ? hur : ts, w: f.properties?.hurricane_force ? 2 : 1.1 },
        })),
    });
  }, [tracks, ready, theme]);

  // ---- alert pulse (Operational: hubs at High/Critical breathe)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !layers.alerts) {
      if (map?.getLayer("hub-pulse")) map.setLayoutProperty("hub-pulse", "visibility", "none");
      return;
    }
    if (!map.getLayer("hub-pulse")) return;
    map.setLayoutProperty("hub-pulse", "visibility", "visible");
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    const t0 = performance.now();
    const loop = (t: number) => {
      const p = ((t - t0) % 2200) / 2200;
      if (map.getLayer("hub-pulse")) {
        map.setPaintProperty("hub-pulse", "circle-radius", ["+", ["get", "r"], 4 + p * 18]);
        map.setPaintProperty("hub-pulse", "circle-stroke-opacity", 0.9 * (1 - p));
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [ready, layers.alerts]);

  // ---- radar: show one frame, loop when playing
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    RADAR_FRAMES.forEach((m, i) => {
      if (map.getLayer(`radar-${m}`))
        map.setPaintProperty(`radar-${m}`, "raster-opacity", layers.radar && i === radarFrame ? (theme === "dark" ? 0.78 : 0.68) : 0);
    });
  }, [radarFrame, layers.radar, ready, theme]);

  useEffect(() => {
    if (!radarPlaying || !layers.radar) return;
    const id = window.setInterval(() => {
      const { radarFrame: f, setRadar } = useStore.getState();
      setRadar({ frame: (f + 1) % RADAR_FRAMES.length });
    }, 650);
    return () => window.clearInterval(id);
  }, [radarPlaying, layers.radar]);

  // ---- follow the conversation: fly to whatever the agent (or the user) focused
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusTick) return;
    const pts = hubs.filter((h) => highlighted.includes(h.id));
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!pts.length) {
      map.flyTo({ ...HOME, duration: reduce ? 0 : 1400 });
    } else if (pts.length === 1) {
      map.flyTo({ center: [pts[0].lon, pts[0].lat], zoom: 6.2, duration: reduce ? 0 : 1800, curve: 1.5, essential: true });
    } else {
      const b = new LngLatBounds();
      pts.forEach((p) => b.extend([p.lon, p.lat]));
      map.fitBounds(b, { padding: { top: 120, bottom: 150, left: 90, right: 90 }, maxZoom: 6, duration: reduce ? 0 : 1800 });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusTick]);

  // ---- HTML chips (crisp text in any script, incl. Hebrew) for highlighted + hovered hubs, or all with labels on
  const map = shown?.map;
  const chipIds = new Set([...highlighted, ...(hovered ? [hovered] : [])]);
  const chips =
    map
      ? hubs
          .filter((h) => chipIds.has(h.id) || layers.labels)
          .map((h) => {
            const p = map.project([h.lon, h.lat]);
            return { ...h, x: p.x, y: p.y, emphasis: chipIds.has(h.id) };
          })
      : [];

  return (
    <div className="absolute inset-0">
      {/* maplibre's own CSS sets .maplibregl-map { position: relative }, so size it explicitly */}
      <div ref={el} className="size-full" aria-label="Map of the 40 hubs" role="region" />
      {shown &&
        createPortal(
          <div className="pointer-events-none absolute inset-0 overflow-hidden" dir="ltr">
            {chips.map((c) => (
              <HubChip key={c.id} x={c.x} y={c.y} name={c.name} value={c.emphasis ? fmt(c.value) : null}
                       tier={c.tier} lens={lens} emphasis={c.emphasis} id={c.id} />
            ))}
          </div>,
          shown.host,
        )}
    </div>
  );
}
