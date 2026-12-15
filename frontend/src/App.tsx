import { useCallback, useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ApiRequestError, analyzeRoutes } from "./api/client";
import { EmptyState, ErrorState, LoadingState } from "./components/AnalysisStates";
import { CheckpointTable } from "./components/CheckpointTable";
import { MapView } from "./components/MapView";
import { MethodologyModal } from "./components/MethodologyModal";
import { RecommendationBanner } from "./components/RecommendationBanner";
import { RouteCard } from "./components/RouteCard";
import { TopBar } from "./components/TopBar";
import { TripForm } from "./components/TripForm";
import { useTheme } from "./hooks/useTheme";
import type { AnalyzeRequest, HeatmapVariable, MapLayerMode } from "./types/trip";
import { defaultDepartureInTimezone } from "./utils/format";

export function App() {
  const { theme, toggleTheme } = useTheme();
  const [methodologyOpen, setMethodologyOpen] = useState(false);
  const [departureIso, setDepartureIso] = useState(() =>
    defaultDepartureInTimezone("America/Denver"),
  );
  const [lastRequest, setLastRequest] = useState<AnalyzeRequest | null>(null);
  const [analysisSeq, setAnalysisSeq] = useState(0);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [highlightedCp, setHighlightedCp] = useState<number | null>(null);
  const [layer, setLayer] = useState<MapLayerMode>("routes");
  const [heatKind, setHeatKind] = useState<HeatmapVariable>("overall");

  const mutation = useMutation({
    mutationFn: analyzeRoutes,
    onSuccess: (res) => {
      const initialRoute = res.recommended_route_id ?? res.routes[0]?.id ?? null;
      setSelectedRouteId(initialRoute);
      setHighlightedCp(null);
      setAnalysisSeq((s) => s + 1);
    },
  });

  const handleSubmit = useCallback(
    (req: AnalyzeRequest) => {
      setLastRequest(req);
      mutation.mutate(req);
    },
    [mutation],
  );

  const handleRetry = useCallback(() => {
    if (lastRequest) mutation.mutate(lastRequest);
  }, [lastRequest, mutation]);

  const handleSelectRoute = useCallback((id: string) => {
    setSelectedRouteId(id);
    setHighlightedCp(null);
  }, []);

  const data = mutation.data;
  const selectedRoute = useMemo(() => {
    if (!data?.routes.length) return null;
    return data.routes.find((r) => r.id === selectedRouteId) ?? data.routes[0];
  }, [data, selectedRouteId]);

  const fastestDuration = useMemo(() => {
    if (!data?.routes.length) return Infinity;
    return Math.min(...data.routes.map((r) => r.duration_s));
  }, [data]);

  const handleArrowNav = useCallback(
    (currentId: string, dir: 1 | -1) => {
      if (!data?.routes.length) return;
      const idx = data.routes.findIndex((r) => r.id === currentId);
      const next = data.routes[idx + dir];
      if (next) {
        const el = document.querySelector<HTMLElement>(`[data-route-id="${next.id}"]`);
        el?.focus();
      }
    },
    [data],
  );

  const serverErrors =
    mutation.error instanceof ApiRequestError ? mutation.error.fieldErrors : undefined;

  return (
    <div className="app">
      <TopBar
        theme={theme}
        onToggleTheme={toggleTheme}
        onOpenMethodology={() => setMethodologyOpen(true)}
      />

      <main className="main">
        <aside className="panel" aria-label="Trip planner">
          <TripForm
            isLoading={mutation.isPending}
            serverErrors={serverErrors}
            departureIso={departureIso}
            onDepartureChange={setDepartureIso}
            onSubmit={handleSubmit}
          />

          <div aria-live="polite">
            {mutation.isPending && <LoadingState />}

            {!mutation.isPending && mutation.isError && (
              <ErrorState
                message={
                  mutation.error instanceof Error
                    ? mutation.error.message
                    : "Unable to analyze routes right now."
                }
                onRetry={handleRetry}
              />
            )}

            {!mutation.isPending && !mutation.isError && !data && <EmptyState />}

            {!mutation.isPending && !mutation.isError && data && (
              <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)" }}>
                <RecommendationBanner data={data} loadLb={lastRequest?.load_lb ?? 0} />

                <div className="cards" role="radiogroup" aria-label="Route options">
                  {data.routes.map((route) => (
                    <RouteCard
                      key={route.id}
                      route={route}
                      originTimezone={data.origin_timezone}
                      selected={selectedRoute?.id === route.id}
                      recommended={data.recommended_route_id === route.id}
                      isFastest={route.duration_s === fastestDuration}
                      onSelect={handleSelectRoute}
                      onArrowNav={handleArrowNav}
                    />
                  ))}
                </div>

                {selectedRoute && (
                  <CheckpointTable
                    routeName={selectedRoute.name}
                    originTimezone={data.origin_timezone}
                    checkpoints={selectedRoute.checkpoints}
                    highlightedIndex={highlightedCp}
                    onSelectCheckpoint={setHighlightedCp}
                  />
                )}
              </div>
            )}
          </div>
        </aside>

        <MapView
          routes={data?.routes ?? []}
          analysisSeq={analysisSeq}
          selectedRouteId={selectedRoute?.id ?? null}
          highlightedCheckpoint={highlightedCp}
          theme={theme}
          layer={layer}
          heatKind={heatKind}
          departureIso={data?.departure_iso ?? departureIso}
          originTimezone={data?.origin_timezone}
          loadLb={lastRequest?.load_lb ?? 45000}
          intervalMiles={lastRequest?.interval_miles ?? 25}
          onSelectRoute={handleSelectRoute}
          onSelectCheckpoint={setHighlightedCp}
          onLayerChange={setLayer}
          onHeatKindChange={setHeatKind}
        />
      </main>

      <MethodologyModal open={methodologyOpen} onClose={() => setMethodologyOpen(false)} />
    </div>
  );
}

export default App;
