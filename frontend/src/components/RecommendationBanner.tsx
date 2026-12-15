import { AlertIcon, InfoIcon, RiskLevelIcon, StarIcon } from "./Icons";
import type { AnalyzeResponse } from "../types/trip";
import { formatDuration, formatNumber } from "../utils/format";

interface RecommendationBannerProps {
  data: AnalyzeResponse;
  loadLb: number;
}

export function RecommendationBanner({ data, loadLb }: RecommendationBannerProps) {
  const ranked = [...data.routes].sort((a, b) => a.rank - b.rank);
  const winner = data.routes.find((r) => r.id === data.recommended_route_id) ?? null;

  return (
    <>
      {data.all_blocked ? (
        <div className="card banner banner--warn" role="status">
          <h2>
            <RiskLevelIcon level={4} /> No safe route right now
          </h2>
          <p>
            Every route has No Travel conditions for a {formatNumber(loadLb)} lb load. Delay
            departure, reduce the load, or check again after the storm passes.
          </p>
        </div>
      ) : data.all_unverified ? (
        <div className="card banner banner--warn" role="status">
          <h2>
            <AlertIcon /> Reliable recommendation unavailable
          </h2>
          <p>{data.why.summary}</p>
        </div>
      ) : (
        winner && (
          <div className="card banner">
            <h2>
              <StarIcon /> Recommended: {winner.name}
            </h2>
            <p>{data.why.summary}</p>
            <details>
              <summary>Why this route</summary>
              <p style={{ marginTop: 8 }}>
                Routes are compared in order: verified weather coverage, No Travel miles, Severe
                miles, High miles, average risk, and travel time. The first step where routes
                differ decides.
              </p>
              <table className="rank">
                <thead>
                  <tr>
                    <th>Route</th>
                    <th>Coverage</th>
                    <th>No Travel</th>
                    <th>Severe</th>
                    <th>High</th>
                    <th>Avg risk</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {ranked.map((r) => (
                    <tr key={r.id} className={r.id === winner.id ? "is-win" : undefined}>
                      <td>
                        {r.name}
                        {r.blocked ? " (No Travel)" : r.insufficient_coverage ? " (Unverified)" : ""}
                      </td>
                      <td>{formatNumber(r.weather_coverage_pct, 0)}%</td>
                      <td>{formatNumber(r.miles_by_level["4"] ?? 0, 1)}</td>
                      <td>{formatNumber(r.miles_by_level["3"] ?? 0, 1)}</td>
                      <td>{formatNumber(r.miles_by_level["2"] ?? 0, 1)}</td>
                      <td>{formatNumber(r.average_risk, 2)}</td>
                      <td>{formatDuration(r.duration_s)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p style={{ fontSize: 12, color: "var(--muted)" }}>
                Routes with No Travel segments or insufficient weather coverage (&lt;80%) are not
                recommended over verified safe routes.
              </p>
            </details>
          </div>
        )
      )}

      {data.partial && (
        <div className="notice" role="status">
          <InfoIcon />
          <span>
            Only {data.routes.length} distinct route alternative
            {data.routes.length === 1 ? "" : "s"} available for this trip.
          </span>
        </div>
      )}

      {data.warnings.map((w, idx) => (
        <div key={idx} className="notice" role="status">
          <AlertIcon />
          <span>{w}</span>
        </div>
      ))}
    </>
  );
}
