import { memo, useEffect, useRef } from "react";
import { RiskChip } from "./RiskChip";
import type { CheckpointItem } from "../types/trip";
import { formatEta, formatNumber } from "../utils/format";

interface CheckpointTableProps {
  routeName: string;
  originTimezone?: string;
  checkpoints: CheckpointItem[];
  highlightedIndex: number | null;
  onSelectCheckpoint: (index: number) => void;
}

export const CheckpointTable = memo(function CheckpointTable({
  routeName,
  originTimezone,
  checkpoints,
  highlightedIndex,
  onSelectCheckpoint,
}: CheckpointTableProps) {
  const rowRefs = useRef<Record<number, HTMLTableRowElement | null>>({});

  useEffect(() => {
    if (highlightedIndex !== null) {
      rowRefs.current[highlightedIndex]?.scrollIntoView({ block: "nearest" });
    }
  }, [highlightedIndex]);

  return (
    <div className="card">
      <h2 className="card__title">Checkpoints: {routeName}</h2>
      <div className="table-wrap">
        <table className="cp">
          <thead>
            <tr>
              <th>Mile</th>
              <th>Place</th>
              <th>ETA</th>
              <th>Wind mph</th>
              <th>Rain in/hr</th>
              <th>Snow in/hr</th>
              <th>Risk</th>
            </tr>
          </thead>
          <tbody>
            {checkpoints.map((cp) => {
              const isHi = highlightedIndex === cp.index;
              return (
                <tr
                  key={cp.index}
                  ref={(el) => {
                    rowRefs.current[cp.index] = el;
                  }}
                  tabIndex={0}
                  className={isHi ? "is-hi" : undefined}
                  aria-selected={isHi}
                  onClick={() => onSelectCheckpoint(cp.index)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectCheckpoint(cp.index);
                    }
                  }}
                >
                  <td>{formatNumber(cp.mile, 1)}</td>
                  <td>{cp.place}</td>
                  <td>{formatEta(cp.eta_iso, originTimezone)}</td>
                  <td>
                    {cp.weather.forecast_unavailable
                      ? "—"
                      : formatNumber(cp.weather.wind_mph, 0)}
                  </td>
                  <td>
                    {cp.weather.forecast_unavailable
                      ? "—"
                      : formatNumber(cp.weather.rain_in_hr, 2)}
                  </td>
                  <td>
                    {cp.weather.forecast_unavailable
                      ? "—"
                      : formatNumber(cp.weather.snow_in_hr, 2)}
                  </td>
                  <td>
                    <RiskChip level={cp.risk.level} label={cp.risk.label} />
                    {cp.risk.reason && <span className="cp__note">{cp.risk.reason}</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
});
