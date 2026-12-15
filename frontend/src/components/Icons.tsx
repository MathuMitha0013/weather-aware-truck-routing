import type { ReactNode } from "react";

interface IconProps {
  className?: string;
}

function Svg({ children, className = "icon" }: { children: ReactNode; className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export function TruckIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M1 6h13v10H1zM14 10h4l3 3v3h-7" />
      <circle cx="6" cy="18" r="2" />
      <circle cx="17" cy="18" r="2" />
    </Svg>
  );
}

export function StarIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M12 2l3 7 7 .6-5.3 4.7 1.6 7.2L12 17.8 5.7 21.5l1.6-7.2L2 9.6 9 9z" />
    </Svg>
  );
}

export function InfoIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v6M12 7.5v.01" />
    </Svg>
  );
}

export function AlertIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M12 3l10 18H2z" />
      <path d="M12 10v5M12 18v.01" />
    </Svg>
  );
}

export function MapIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14" />
    </Svg>
  );
}

export function PlayIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M7 4l13 8-13 8z" />
    </Svg>
  );
}

export function PauseIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M7 4h3v16H7zM14 4h3v16h-3z" />
    </Svg>
  );
}

export function RiskLevelIcon({ level, className }: { level: number | null; className?: string }) {
  switch (level) {
    case 0:
      return (
        <Svg className={className}>
          <path d="M5 12l5 5 9-10" />
        </Svg>
      );
    case 1:
      return (
        <Svg className={className}>
          <path d="M5 12h14" />
          <path d="M5 8h14" opacity={0.5} />
        </Svg>
      );
    case 2:
      return (
        <Svg className={className}>
          <path d="M12 4l10 17H2z" />
          <path d="M12 10v4M12 17.5v.01" />
        </Svg>
      );
    case 3:
      return (
        <Svg className={className}>
          <path d="M12 2l10 10-10 10L2 12z" />
          <path d="M12 8v5M12 16v.01" />
        </Svg>
      );
    case 4:
      return (
        <Svg className={className}>
          <circle cx="12" cy="12" r="9" />
          <path d="M6 6l12 12" />
        </Svg>
      );
    default:
      return <InfoIcon className={className} />;
  }
}
