import type { RiskLevel } from "../types/trip";

export const LEVEL_LABELS: Record<RiskLevel, string> = {
  0: "Low",
  1: "Moderate",
  2: "High",
  3: "Severe",
  4: "No Travel",
};

export const ROUTE_COLORS: Record<string, string> = {
  A: "var(--route-a)",
  B: "var(--route-b)",
  C: "var(--route-c)",
};

export function formatDuration(seconds: number): string {
  const totalMin = Math.max(0, Math.round(seconds / 60));
  const h = Math.floor(totalMin / 60);
  const m = totalMin % 60;
  return `${h}h ${String(m).padStart(2, "0")}m`;
}

export function formatEta(
  isoString: string,
  timeZone?: string,
  includeDate = false,
): string {
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  const opts: Intl.DateTimeFormatOptions = {
    weekday: "short",
    ...(includeDate ? { month: "short", day: "numeric" } : {}),
    hour: "numeric",
    minute: "2-digit",
    ...(timeZone ? { timeZone, timeZoneName: "short" } : {}),
  };
  try {
    return d.toLocaleString("en-US", opts);
  } catch {
    const { timeZone: _tz, timeZoneName: _tzn, ...fallback } = opts;
    void _tz;
    void _tzn;
    return d.toLocaleString("en-US", fallback);
  }
}

export function formatNumber(value: number, decimals = 0): string {
  return value.toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function defaultDepartureInTimezone(timeZone?: string): string {
  const target = new Date(Date.now() + 3600_000);
  if (timeZone) {
    try {
      const parts = new Intl.DateTimeFormat("en-CA", {
        timeZone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        hourCycle: "h23",
      }).formatToParts(target);
      const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
      const year = get("year");
      const month = get("month");
      const day = get("day");
      const hour = get("hour").padStart(2, "0");
      if (year && month && day && hour) {
        return `${year}-${month}-${day}T${hour}:00`;
      }
    } catch {
      // Fallback below if an invalid IANA timezone is passed
    }
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${target.getFullYear()}-${pad(target.getMonth() + 1)}-${pad(target.getDate())}T${pad(target.getHours())}:00`;
}

export function defaultDepartureLocal(): string {
  return defaultDepartureInTimezone();
}

export interface RiskBarSegment {
  level: RiskLevel;
  label: string;
  miles: number;
  percent: number;
}

export function computeRiskBarSegments(
  milesByLevel: Record<string, number>,
  totalMiles: number,
): RiskBarSegment[] {
  const levels: RiskLevel[] = [0, 1, 2, 3, 4];
  const rawTotal = levels.reduce<number>(
    (sum, lvl) => sum + Math.max(0, milesByLevel[String(lvl)] ?? 0),
    0,
  );
  const denom = totalMiles > 0 ? totalMiles : rawTotal;

  return levels.map((level) => {
    const miles = Math.max(0, milesByLevel[String(level)] ?? 0);
    const percent = denom > 0 ? Math.min(100, (miles / denom) * 100) : 0;
    return {
      level,
      label: LEVEL_LABELS[level],
      miles,
      percent,
    };
  });
}
