import type { StyleSpecification } from "maplibre-gl";

export type MapTheme = "dark" | "light";

/** Radar frames from the Iowa Environmental Mesonet NEXRAD composite: 5-minute steps, oldest first. */
export const RADAR_FRAMES = [50, 45, 40, 35, 30, 25, 20, 15, 10, 5, 0];
const radarTiles = (m: number) =>
  `https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-900913${m ? `-m${String(m).padStart(2, "0")}m` : ""}/{z}/{x}/{y}.png`;

// Graphite basemap ("Synoptic"): neutral land and water so the risk spectrum and radar carry the colour.
const P = {
  dark: {
    land: "#101416",
    water: "#050607",
    waterLine: "#1f2629",
    state: "rgba(200,212,214,0.16)",
    country: "rgba(215,225,227,0.42)",
    road: "rgba(190,200,202,0.12)",
    label: "#9aa4a6",
    halo: "#050607",
    shadow: "#000000",
    highlight: "rgba(220,232,234,0.12)",
    accent: "rgba(24,30,32,0.8)",
    sky: "#0b0d0e",
    horizon: "#1c2a2c",
  },
  light: {
    land: "#eef1f0",
    water: "#c3cfd1",
    waterLine: "#a9b7ba",
    state: "rgba(40,50,54,0.3)",
    country: "rgba(30,38,42,0.6)",
    road: "rgba(60,70,74,0.18)",
    label: "#3e474b",
    halo: "#ffffff",
    shadow: "rgba(30,40,44,0.45)",
    highlight: "#ffffff",
    accent: "rgba(214,221,220,0.9)",
    sky: "#dfe5e4",
    horizon: "#ffffff",
  },
};

export function buildStyle(theme: MapTheme): StyleSpecification {
  const c = P[theme];
  return {
    version: 8,
    projection: { type: "globe" },
    sky: {
      "sky-color": c.sky,
      "horizon-color": c.horizon,
      "fog-color": c.sky,
      "sky-horizon-blend": 0.6,
      "horizon-fog-blend": 0.6,
      "fog-ground-blend": 0.4,
      "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 1, 5, 1, 8, 0],
    },
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: {
      omt: { type: "vector", url: "https://tiles.openfreemap.org/planet", attribution: "© OpenStreetMap · OpenFreeMap" },
      dem: {
        type: "raster-dem",
        tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
        encoding: "terrarium",
        tileSize: 256,
        maxzoom: 10,
        attribution: "Terrain: Mapzen / AWS Open Data",
      },
      ...Object.fromEntries(
        RADAR_FRAMES.map((m) => [
          `radar-${m}`,
          {
            type: "raster" as const,
            tiles: [radarTiles(m)],
            tileSize: 256,
            maxzoom: 9,
            attribution: "Radar: NWS NEXRAD via Iowa Environmental Mesonet",
          },
        ]),
      ),
      hubs: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      tracks: { type: "geojson", data: { type: "FeatureCollection", features: [] }, attribution: "Tracks: NOAA NHC HURDAT2" },
    },
    layers: [
      { id: "land", type: "background", paint: { "background-color": c.land } },
      {
        id: "relief",
        type: "hillshade",
        source: "dem",
        paint: {
          "hillshade-exaggeration": theme === "dark" ? 0.55 : 0.4,
          "hillshade-shadow-color": c.shadow,
          "hillshade-highlight-color": c.highlight,
          "hillshade-accent-color": c.accent,
          "hillshade-illumination-direction": 315,
        },
      },
      { id: "water", type: "fill", source: "omt", "source-layer": "water", paint: { "fill-color": c.water } },
      {
        id: "water-edge",
        type: "line",
        source: "omt",
        "source-layer": "water",
        paint: { "line-color": c.waterLine, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.4, 8, 1] },
      },
      {
        id: "roads",
        type: "line",
        source: "omt",
        "source-layer": "transportation",
        minzoom: 5,
        filter: ["in", ["get", "class"], ["literal", ["motorway", "trunk"]]],
        paint: { "line-color": c.road, "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.5, 10, 1.6] },
      },
      {
        id: "states",
        type: "line",
        source: "omt",
        "source-layer": "boundary",
        filter: ["==", ["get", "admin_level"], 4],
        paint: { "line-color": c.state, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.5, 8, 1.2] },
      },
      {
        id: "countries",
        type: "line",
        source: "omt",
        "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": c.country, "line-width": 1 },
      },
      ...RADAR_FRAMES.map((m) => ({
        id: `radar-${m}`,
        type: "raster" as const,
        source: `radar-${m}`,
        paint: { "raster-opacity": 0, "raster-fade-duration": 0, "raster-resampling": "linear" as const },
      })),
      {
        id: "tracks",
        type: "line",
        source: "tracks",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": ["interpolate", ["linear"], ["zoom"], 3, ["get", "w"], 8, ["*", ["get", "w"], 2]],
          "line-opacity": 0.85,
        },
      },
      {
        id: "cities",
        type: "symbol",
        source: "omt",
        "source-layer": "place",
        minzoom: 4.5,
        filter: ["==", ["get", "class"], "city"],
        layout: {
          "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]],
          "text-font": ["Noto Sans Regular"],
          "text-size": ["interpolate", ["linear"], ["zoom"], 4.5, 10, 8, 13],
        },
        paint: { "text-color": c.label, "text-halo-color": c.halo, "text-halo-width": 1.2, "text-opacity": 0.8 },
      },
    ],
  } as StyleSpecification;
}
