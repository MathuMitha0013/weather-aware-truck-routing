import type { Theme } from "../hooks/useTheme";

interface ThemeToggleProps {
  theme: Theme;
  onToggle: () => void;
}

export function ThemeToggle({ theme, onToggle }: ThemeToggleProps) {
  const isDark = theme === "dark";
  return (
    <button
      className="btn btn--ghost-light"
      type="button"
      aria-pressed={isDark}
      onClick={onToggle}
    >
      {isDark ? "Light theme" : "Dark theme"}
    </button>
  );
}
