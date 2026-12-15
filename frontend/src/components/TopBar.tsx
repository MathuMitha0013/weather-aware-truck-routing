import { TruckIcon } from "./Icons";
import { ThemeToggle } from "./ThemeToggle";
import type { Theme } from "../hooks/useTheme";

interface TopBarProps {
  theme: Theme;
  onToggleTheme: () => void;
  onOpenMethodology: () => void;
}

export function TopBar({ theme, onToggleTheme, onOpenMethodology }: TopBarProps) {
  return (
    <header className="topbar">
      <div className="topbar__logo" aria-hidden="true">
        <TruckIcon />
      </div>
      <span className="topbar__name">Weather-Aware Truck Routing</span>
      <span className="topbar__units" title="Units in use">
        Imperial: mi, mph, in/hr, lb
      </span>
      <button className="btn btn--ghost-light" type="button" onClick={onOpenMethodology}>
        Methodology
      </button>
      <ThemeToggle theme={theme} onToggle={onToggleTheme} />
    </header>
  );
}
