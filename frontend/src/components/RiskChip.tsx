import { RiskLevelIcon } from "./Icons";
import { LEVEL_LABELS } from "../utils/format";
import type { RiskLevel } from "../types/trip";

interface RiskChipProps {
  level: RiskLevel | null;
  label?: string;
}

export function RiskChip({ level, label }: RiskChipProps) {
  const text = label ?? (level !== null ? LEVEL_LABELS[level] : "Unavailable");
  const modifier = level !== null ? `chip--${level}` : "chip--unknown";

  return (
    <span className={`chip ${modifier}`}>
      <RiskLevelIcon level={level} />
      {text}
    </span>
  );
}
