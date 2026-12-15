import { memo } from "react";
import { computeRiskBarSegments, formatNumber } from "../utils/format";

interface RiskBarProps {
  milesByLevel: Record<string, number>;
  totalMiles: number;
  showLegend?: boolean;
}

export const RiskBar = memo(function RiskBar({
  milesByLevel,
  totalMiles,
  showLegend = true,
}: RiskBarProps) {
  const segments = computeRiskBarSegments(milesByLevel, totalMiles);
  const ariaSummary = segments
    .map((s) => `${s.label} ${formatNumber(s.miles, 1)} mi`)
    .join(", ");

  return (
    <div>
      <div className="bar" role="img" aria-label={`Miles by risk: ${ariaSummary}`}>
        {segments.map((s) =>
          s.miles > 0 ? (
            <span
              key={s.level}
              className={`seg-${s.level}`}
              style={{ width: `${s.percent}%` }}
              title={`${s.label}: ${formatNumber(s.miles, 1)} mi`}
            />
          ) : null,
        )}
      </div>
      {showLegend && (
        <ul className="legend">
          {segments.map((s) => (
            <li key={s.level}>
              <span className={`sw sw--${s.level}`} aria-hidden="true" /> {s.label}{" "}
              {formatNumber(s.miles, 0)} mi
            </li>
          ))}
        </ul>
      )}
    </div>
  );
});
