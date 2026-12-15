import { memo, type KeyboardEvent } from "react";
import { AlertIcon, RiskLevelIcon, StarIcon } from "./Icons";
import { RiskBar } from "./RiskBar";
import type { RiskLevel, RouteResult } from "../types/trip";
import {
  formatDuration,
  formatEta,
  formatNumber,
  LEVEL_LABELS,
  ROUTE_COLORS,
} from "../utils/format";

interface RouteCardProps {
  route: RouteResult;
  originTimezone?: string;
  selected: boolean;
  recommended: boolean;
  isFastest: boolean;
  onSelect: (id: string) => void;
  onArrowNav?: (currentId: string, direction: 1 | -1) => void;
}

export const RouteCard = memo(function RouteCard({
  route,
  originTimezone,
  selected,
  recommended,
  isFastest,
  onSelect,
  onArrowNav,
}: RouteCardProps) {
  const highCount = route.checkpoints.filter((c) => c.risk.level === 2).length;
  const severeCount = route.checkpoints.filter((c) => c.risk.level === 3).length;
  const roundedLevel = Math.min(4, Math.max(0, Math.round(route.average_risk))) as RiskLevel;
  const routeColor = ROUTE_COLORS[route.id] ?? "var(--route-a)";
  const hasMissingWeather = route.weather_coverage_pct < 100 || route.unavailable_miles > 0;

  const handleKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect(route.id);
    } else if (onArrowNav && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      onArrowNav(route.id, e.key === "ArrowDown" ? 1 : -1);
    }
  };

  return (
    <article
      className={`card route-card${route.blocked ? " is-undrivable" : ""}`}
      role="radio"
      aria-checked={selected}
      tabIndex={0}
      data-route-id={route.id}
      aria-label={`${route.name}, ${route.via_summary}${recommended ? ", recommended" : ""}`}
      onClick={() => onSelect(route.id)}
      onKeyDown={handleKeyDown}
    >
      <div className="route-card__head">
        <span className="route-card__key" style={{ background: routeColor }}>
          {route.id}
        </span>
        <div>
          <h3>
            {route.name}{" "}
            {isFastest && <span className="badge badge--plain">Fastest</span>}
          </h3>
          <div className="route-card__via">{route.via_summary}</div>
        </div>
        {recommended && (
          <span className="badge">
            <StarIcon />
            Recommended
          </span>
        )}
      </div>

      <div className="stats">
        <div className="stat">
          <b>{formatNumber(route.distance_mi, 1)} mi</b>
          <span>Distance</span>
        </div>
        <div className="stat">
          <b>{formatDuration(route.duration_s)}</b>
          <span>Duration</span>
        </div>
        <div className="stat">
          <b>{formatEta(route.eta_iso, originTimezone)}</b>
          <span>ETA</span>
        </div>
      </div>

      <RiskBar milesByLevel={route.miles_by_level} totalMiles={route.distance_mi} />

      <div className="route-card__foot">
        <span>
          Avg risk{" "}
          <b>
            {formatNumber(route.average_risk, 1)} / 4 ({LEVEL_LABELS[roundedLevel]})
          </b>
        </span>
        <span>
          Coverage <b>{formatNumber(route.weather_coverage_pct, 0)}%</b>
        </span>
        <span>
          High checkpoints <b>{highCount}</b>
        </span>
        <span>
          Severe checkpoints <b>{severeCount}</b>
        </span>
      </div>

      {hasMissingWeather && (
        <div className="notice" style={{ marginTop: "var(--s-1)" }} role="status">
          <AlertIcon />
          <span>
            Unverified Weather: {formatNumber(route.weather_coverage_pct, 0)}% forecast coverage (
            {formatNumber(route.unavailable_miles, 1)} mi unavailable)
          </span>
        </div>
      )}

      {route.blocked && (
        <div className="nt-warn">
          <RiskLevelIcon level={4} />
          Not drivable with this load
        </div>
      )}
    </article>
  );
});
