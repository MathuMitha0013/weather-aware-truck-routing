import { memo, useEffect, useState } from "react";
import { PauseIcon, PlayIcon } from "./Icons";

interface ForecastSliderProps {
  hour: number;
  departureIso: string;
  disabled?: boolean;
  onHourChange: (hour: number) => void;
}

const TICKS = [0, 6, 12, 18, 24, 30, 36, 42, 48];

export const ForecastSlider = memo(function ForecastSlider({
  hour,
  departureIso,
  disabled = false,
  onHourChange,
}: ForecastSliderProps) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing || disabled) return;
    const id = window.setInterval(() => {
      onHourChange((hour + 1) % 49);
    }, 450);
    return () => window.clearInterval(id);
  }, [playing, disabled, hour, onHourChange]);

  useEffect(() => {
    if (disabled && playing) setPlaying(false);
  }, [disabled, playing]);

  const baseDate = new Date(departureIso);
  const targetDate = Number.isNaN(baseDate.getTime())
    ? new Date(Date.now() + hour * 3600_000)
    : new Date(baseDate.getTime() + hour * 3600_000);

  const labelText = `+${hour}h, ${targetDate.toLocaleString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  })}`;

  return (
    <div className="forecast panelbox">
      <div className="forecast__label">
        <span>Forecast time: {labelText}</span>
        <span style={{ color: "var(--muted)", fontWeight: 500 }}>
          Drives the weather heatmap
        </span>
      </div>
      <button
        className="btn"
        type="button"
        disabled={disabled}
        aria-label={playing ? "Pause forecast" : "Play forecast"}
        onClick={() => setPlaying((p) => !p)}
      >
        {playing ? (
          <>
            <PauseIcon /> Pause
          </>
        ) : (
          <>
            <PlayIcon /> Play
          </>
        )}
      </button>
      <div>
        <input
          type="range"
          min={0}
          max={48}
          step={1}
          value={hour}
          disabled={disabled}
          aria-label="Hours from departure"
          aria-valuetext={labelText}
          onChange={(e) => onHourChange(Number(e.target.value))}
        />
        <div className="ticks">
          {TICKS.map((h) => (
            <span key={h} style={{ left: `${(h / 48) * 100}%` }}>
              {h}h
            </span>
          ))}
        </div>
      </div>
    </div>
  );
});
