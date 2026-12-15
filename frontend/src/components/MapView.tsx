import { memo, useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import maplibregl, { type GeoJSONSource, type Map as MapLibreMap, type Popup } from "maplibre-gl";
import { fetchRouteHeatmap } from "../api/client";
import { ForecastSlider } from "./ForecastSlider";
import { RiskLevelIcon } from "./Icons";
import type {
  HeatmapVariable,
  IntervalMiles,
  MapLayerMode,
  RiskLevel,
  RouteResult,
} from "../types/trip";
import { LEVEL_LABELS } from "../utils/format";
import {
  buildHeatmapColorExpression,
  buildHeatmapOpacityExpression,
  buildHeatmapRadiusExpression,
} from "../utils/heatmapExpressions";
import {
  buildCheckpointsGeoJson,
  buildEndpointsGeoJson,
  buildRoutesGeoJson,
  computeRoutesBounds,
  createBasemapStyle,
  formatCheckpointPopupHtml,
} from "../utils/mapLayers";

interface MapViewProps {
  routes: RouteResult[];
  analysisSeq: number;
  selectedRouteId: string | null;
  highlightedCheckpoint: number | null;
  theme: "light" | "dark";
  layer: MapLayerMode;
  heatKind: HeatmapVariable;
  departureIso: string;
  originTimezone?: string;
  loadLb: number;
  intervalMiles: IntervalMiles;
  onSelectRoute: (routeId: string) => void;
  onSelectCheckpoint: (index: number | null) => void;
  onLayerChange: (layer: MapLayerMode) => void;
  onHeatKindChange: (kind: HeatmapVariable) => void;
}

const LEVELS: RiskLevel[] = [0, 1, 2, 3, 4];
const EMPTY_HEATMAP = { type: "FeatureCollection" as const, features: [] };

export const MapView = memo(function MapView({
  routes,
  analysisSeq,
  selectedRouteId,
  highlightedCheckpoint,
  theme,
  layer,
  heatKind,
  departureIso,
  originTimezone,
  loadLb,
  intervalMiles,
  onSelectRoute,
  onSelectCheckpoint,
  onLayerChange,
  onHeatKindChange,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const popupRef = useRef<Popup | null>(null);
  const hourRef = useRef(0);
  const rafRef = useRef<number | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapFailed, setMapFailed] = useState(false);

  const routesRef = useRef(routes);
  routesRef.current = routes;
  const selectedRouteIdRef = useRef(selectedRouteId);
  selectedRouteIdRef.current = selectedRouteId;
  const heatKindRef = useRef(heatKind);
  heatKindRef.current = heatKind;
  const originTimezoneRef = useRef(originTimezone);
  originTimezoneRef.current = originTimezone;
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;
  const onSelectCheckpointRef = useRef(onSelectCheckpoint);
  onSelectCheckpointRef.current = onSelectCheckpoint;

  const selectedRoute = routes.find((r) => r.id === selectedRouteId) ?? routes[0] ?? null;

  const heatmapQuery = useQuery({
    queryKey: [
      "route-heatmap",
      analysisSeq,
      selectedRoute?.id ?? null,
      selectedRoute?.geometry ?? null,
      departureIso,
      loadLb,
      intervalMiles,
    ],
    queryFn: () =>
      fetchRouteHeatmap({
        geometry: selectedRoute!.geometry,
        departure_iso: departureIso,
        timezone: originTimezone,
        load_lb: loadLb,
        interval_miles: intervalMiles,
      }),
    enabled: Boolean(selectedRoute),
    staleTime: 30 * 60 * 1000,
    retry: 1,
  });

  // Initialize MapLibre instance once
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let map: MapLibreMap;
    try {
      map = new maplibregl.Map({
        container,
        style: createBasemapStyle(theme),
        center: [-98.5, 39.5],
        zoom: 4.5,
      });
    } catch {
      setMapFailed(true);
      return;
    }

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    mapRef.current = map;

    map.on("load", () => {
      map.addSource("heatmap-source", {
        type: "geojson",
        data: EMPTY_HEATMAP,
      });
      // Soft-blurred circle corridor layer preserves exact per-level colors (0..4)
      // and keeps Low (0) clearly visible without additive kernel density over-saturation.
      map.addLayer({
        id: "corridor-heatmap",
        type: "circle",
        source: "heatmap-source",
        layout: {
          visibility: "none",
        },
        paint: {
          "circle-radius": buildHeatmapRadiusExpression(),
          "circle-blur": 0.9,
          "circle-color": buildHeatmapColorExpression(0, heatKindRef.current),
          "circle-opacity": buildHeatmapOpacityExpression(0, heatKindRef.current),
        },
      });

      map.addSource("routes-source", {
        type: "geojson",
        data: buildRoutesGeoJson([], null, theme),
      });
      map.addLayer({
        id: "routes-casing",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#ffffff",
          "line-width": ["case", ["==", ["get", "selected"], 1], 9, 5],
          "line-opacity": ["case", ["==", ["get", "selected"], 1], 0.9, 0.55],
        },
      });
      map.addLayer({
        id: "routes-line",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": ["case", ["==", ["get", "selected"], 1], 5.5, 3],
          "line-opacity": ["case", ["==", ["get", "selected"], 1], 1, 0.65],
        },
      });

      map.addSource("checkpoints-source", {
        type: "geojson",
        data: buildCheckpointsGeoJson(null, null, theme),
      });
      map.addLayer({
        id: "checkpoints-highlight",
        type: "circle",
        source: "checkpoints-source",
        filter: ["==", ["get", "highlighted"], 1],
        paint: {
          "circle-radius": 13,
          "circle-color": "transparent",
          "circle-stroke-color": "#0a7ab5",
          "circle-stroke-width": 3,
        },
      });
      map.addLayer({
        id: "checkpoints-circle",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": ["case", ["==", ["get", "highlighted"], 1], 8.5, 6.5],
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });

      map.addSource("endpoints-source", {
        type: "geojson",
        data: buildEndpointsGeoJson(null),
      });
      map.addLayer({
        id: "endpoints-pin",
        type: "circle",
        source: "endpoints-source",
        paint: {
          "circle-radius": 9,
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2.5,
        },
      });
      map.addLayer({
        id: "endpoints-label",
        type: "symbol",
        source: "endpoints-source",
        layout: {
          "text-field": ["get", "label"],
          "text-offset": [0, -1.5],
          "text-size": 12,
          "text-font": ["Noto Sans Bold"],
        },
        paint: {
          "text-color": "#10242b",
          "text-halo-color": "#ffffff",
          "text-halo-width": 2,
        },
      });

      map.on("mouseenter", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
      });
      map.on("mouseenter", "routes-line", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-line", () => {
        map.getCanvas().style.cursor = "";
      });

      map.on("click", "checkpoints-circle", (e) => {
        const feat = e.features?.[0];
        if (!feat) return;
        const cpIdx = Number(feat.properties?.index);
        if (!Number.isNaN(cpIdx)) {
          onSelectCheckpointRef.current(cpIdx);
        }
      });

      map.on("click", "routes-line", (e) => {
        const feat = e.features?.[0];
        const routeId = feat?.properties?.id;
        if (typeof routeId === "string" && routeId !== selectedRouteIdRef.current) {
          onSelectRouteRef.current(routeId);
        }
      });

      setMapReady(true);
    });

    const ro = new ResizeObserver(() => {
      map.resize();
    });
    ro.observe(container);

    return () => {
      ro.disconnect();
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      popupRef.current?.remove();
      popupRef.current = null;
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Switch basemap visibility & text halo when theme changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer("basemap-bg")) {
      map.setPaintProperty(
        "basemap-bg",
        "background-color",
        theme === "dark" ? "#0a1a20" : "#eef3f5",
      );
    }
    if (map.getLayer("basemap-light")) {
      map.setLayoutProperty("basemap-light", "visibility", theme === "light" ? "visible" : "none");
    }
    if (map.getLayer("basemap-dark")) {
      map.setLayoutProperty("basemap-dark", "visibility", theme === "dark" ? "visible" : "none");
    }
    if (map.getLayer("endpoints-label")) {
      map.setPaintProperty("endpoints-label", "text-color", theme === "dark" ? "#e6f1f4" : "#10242b");
      map.setPaintProperty(
        "endpoints-label",
        "text-halo-color",
        theme === "dark" ? "#10262e" : "#ffffff",
      );
    }
  }, [theme, mapReady]);

  // Update routes, checkpoints, endpoints GeoJSON sources
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const routesSource = map.getSource("routes-source") as GeoJSONSource | undefined;
    routesSource?.setData(buildRoutesGeoJson(routes, selectedRouteId, theme));

    const cpSource = map.getSource("checkpoints-source") as GeoJSONSource | undefined;
    cpSource?.setData(buildCheckpointsGeoJson(selectedRoute, highlightedCheckpoint, theme));

    const endSource = map.getSource("endpoints-source") as GeoJSONSource | undefined;
    endSource?.setData(buildEndpointsGeoJson(selectedRoute));
  }, [routes, selectedRoute, selectedRouteId, highlightedCheckpoint, theme, mapReady]);

  // Update heatmap source ONLY when fetched corridor data changes (never on slider scrub)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const heatSource = map.getSource("heatmap-source") as GeoJSONSource | undefined;
    if (!heatSource) return;
    heatSource.setData(heatmapQuery.data ?? EMPTY_HEATMAP);
  }, [heatmapQuery.data, mapReady]);

  // Reset slider hour ref and paint expressions on every new successful analysis
  useEffect(() => {
    hourRef.current = 0;
    const map = mapRef.current;
    if (!map || !mapReady || !map.getLayer("corridor-heatmap")) return;
    map.setPaintProperty(
      "corridor-heatmap",
      "circle-color",
      buildHeatmapColorExpression(0, heatKindRef.current),
    );
    map.setPaintProperty(
      "corridor-heatmap",
      "circle-opacity",
      buildHeatmapOpacityExpression(0, heatKindRef.current),
    );
  }, [analysisSeq, mapReady]);

  // Toggle heatmap visibility and variable paint properties
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !map.getLayer("corridor-heatmap")) return;
    map.setLayoutProperty(
      "corridor-heatmap",
      "visibility",
      layer === "heat" ? "visible" : "none",
    );
    map.setPaintProperty(
      "corridor-heatmap",
      "circle-color",
      buildHeatmapColorExpression(hourRef.current, heatKind),
    );
    map.setPaintProperty(
      "corridor-heatmap",
      "circle-opacity",
      buildHeatmapOpacityExpression(hourRef.current, heatKind),
    );
  }, [layer, heatKind, mapReady]);

  // rAF-throttled paint-only update during slider scrub (0 setData, 0 network, 0 React re-renders)
  const handleSliderHour = useCallback((nextHour: number) => {
    hourRef.current = nextHour;
    if (rafRef.current !== null) return;
    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = null;
      const map = mapRef.current;
      if (!map || !map.getLayer("corridor-heatmap")) return;
      map.setPaintProperty(
        "corridor-heatmap",
        "circle-color",
        buildHeatmapColorExpression(hourRef.current, heatKindRef.current),
      );
      map.setPaintProperty(
        "corridor-heatmap",
        "circle-opacity",
        buildHeatmapOpacityExpression(hourRef.current, heatKindRef.current),
      );
    });
  }, []);

  // Fit bounds when routes or selected route changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || routes.length === 0) return;
    const targetRoutes = selectedRoute ? [selectedRoute] : routes;
    const bounds = computeRoutesBounds(targetRoutes);
    if (bounds) {
      map.fitBounds(bounds, {
        padding: { top: 80, right: 60, bottom: 150, left: 60 },
        duration: 500,
      });
    }
  }, [routes, selectedRoute, mapReady]);

  // Show popup and ease map to highlighted checkpoint
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    popupRef.current?.remove();
    popupRef.current = null;

    if (!selectedRoute || highlightedCheckpoint === null) return;
    const cp = selectedRoute.checkpoints.find((c) => c.index === highlightedCheckpoint);
    if (!cp) return;

    const popup = new maplibregl.Popup({ offset: 14, maxWidth: "260px" })
      .setLngLat([cp.lng, cp.lat])
      .setHTML(formatCheckpointPopupHtml(cp, originTimezoneRef.current))
      .addTo(map);

    map.easeTo({ center: [cp.lng, cp.lat], duration: 300 });

    popup.on("close", () => {
      onSelectCheckpointRef.current(null);
    });
    popupRef.current = popup;
  }, [selectedRoute, highlightedCheckpoint, mapReady]);

  const heatmapNotice =
    layer === "heat" && selectedRoute
      ? heatmapQuery.isLoading
        ? "Loading corridor heatmap…"
        : heatmapQuery.isError
          ? "Corridor heatmap unavailable"
          : heatmapQuery.data?.warnings?.[0] ?? null
      : null;

  return (
    <section className="mapwrap" aria-label="Route map">
      <div ref={containerRef} className="mapwrap__canvas" />

      {mapFailed && (
        <div className="map-placeholder">
          <div>
            <strong>Map WebGL context unavailable</strong>
            <div style={{ fontSize: "var(--fs-xs)", marginTop: 6 }}>
              Route comparison and checkpoint risk details remain available in the left panel.
            </div>
          </div>
        </div>
      )}

      <div className="map-ctl map-ctl--tl">
        <div className="tabs" role="group" aria-label="Map layer">
          <button
            type="button"
            aria-pressed={layer === "routes"}
            onClick={() => onLayerChange("routes")}
          >
            Routes
          </button>
          <button
            type="button"
            aria-pressed={layer === "heat"}
            onClick={() => onLayerChange("heat")}
          >
            Weather heatmap
          </button>
        </div>

        {layer === "heat" && (
          <div className="tabs tabs--sm" role="group" aria-label="Heatmap variable">
            {(
              [
                ["overall", "Overall risk"],
                ["wind", "Wind"],
                ["rain", "Rain"],
                ["snow", "Snow"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={heatKind === key}
                onClick={() => onHeatKindChange(key)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>

      {heatmapNotice && (
        <div className="map-ctl map-ctl--tr" style={{ maxWidth: 300 }}>
          <div className="panelbox">{heatmapNotice}</div>
        </div>
      )}

      <div className="map-ctl map-ctl--bl">
        <div className="panelbox">
          <ul className="legend-map">
            {LEVELS.map((lvl) => (
              <li key={lvl}>
                <span style={{ color: `var(--risk-${lvl})`, display: "inline-flex" }}>
                  <RiskLevelIcon level={lvl} />
                </span>
                <span>{LEVEL_LABELS[lvl]}</span>
              </li>
            ))}
            {layer === "heat" && (
              <li style={{ color: "var(--muted)" }}>
                Heatmap: {heatKind === "overall" ? "overall risk" : heatKind}
              </li>
            )}
          </ul>
        </div>
      </div>

      <ForecastSlider
        key={analysisSeq}
        departureIso={departureIso}
        timeZone={originTimezone}
        disabled={routes.length === 0}
        onHourChange={handleSliderHour}
      />
    </section>
  );
});
