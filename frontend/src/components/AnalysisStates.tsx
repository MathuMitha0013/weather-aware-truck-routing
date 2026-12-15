import { useEffect, useState } from "react";
import { AlertIcon, MapIcon } from "./Icons";

const STEPS = ["Routing", "Sampling weather", "Scoring", "Done"];

export function EmptyState() {
  return (
    <div className="card empty">
      <MapIcon className="" />
      <h2>No routes analyzed yet</h2>
      <p>
        Enter your trip and select Analyze routes to compare weather risk along three route options.
      </p>
    </div>
  );
}

export function LoadingState() {
  const [stepIdx, setStepIdx] = useState(0);

  useEffect(() => {
    const timers = [1, 2, 3].map((i) => window.setTimeout(() => setStepIdx(i), i * 550));
    return () => timers.forEach(window.clearTimeout);
  }, []);

  return (
    <>
      <div className="card">
        <ol className="stepper" aria-label="Analysis progress">
          {STEPS.map((label, i) => (
            <li
              key={label}
              className={i < stepIdx ? "is-done" : i === stepIdx ? "is-active" : undefined}
            >
              <i>{i < stepIdx ? "✓" : i + 1}</i>
              {label}
            </li>
          ))}
        </ol>
      </div>
      <div className="cards" aria-hidden="true">
        <div className="skel" />
        <div className="skel" />
        <div className="skel" />
      </div>
    </>
  );
}

interface ErrorStateProps {
  message: string;
  onRetry: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <div className="card err" role="alert">
      <h2 className="card__title" style={{ color: "var(--risk-3-fg)" }}>
        <AlertIcon /> Route analysis failed
      </h2>
      <p>{message}</p>
      <button className="btn btn--primary" type="button" onClick={onRetry}>
        Retry analysis
      </button>
    </div>
  );
}
