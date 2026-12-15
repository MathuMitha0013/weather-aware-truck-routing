import { useEffect, useRef } from "react";

interface MethodologyModalProps {
  open: boolean;
  onClose: () => void;
}

export function MethodologyModal({ open, onClose }: MethodologyModalProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="methTitle"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <h2 id="methTitle" style={{ marginTop: 0 }}>
        Methodology
      </h2>
      <p>
        Each checkpoint is scored on sustained wind, rain, and snow at the truck&apos;s estimated
        arrival time. The worst of the three sets the base level, then load rules can raise it.
      </p>
      <table className="meth">
        <thead>
          <tr>
            <th>Level</th>
            <th>Wind (mph)</th>
            <th>Rain (in/hr)</th>
            <th>Snow (in/hr)</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Low</td>
            <td>under 25</td>
            <td>under 0.10</td>
            <td>under 0.5</td>
          </tr>
          <tr>
            <td>Moderate</td>
            <td>25 to &lt; 35</td>
            <td>0.10 to &lt; 0.25</td>
            <td>0.5 to &lt; 1.0</td>
          </tr>
          <tr>
            <td>High</td>
            <td>35 to &lt; 45</td>
            <td>0.25 to &lt; 0.50</td>
            <td>1.0 to &lt; 2.0</td>
          </tr>
          <tr>
            <td>Severe</td>
            <td>45 to &lt; 55</td>
            <td>0.50 to 1.00 inclusive</td>
            <td>2.0 to 3.0 inclusive</td>
          </tr>
          <tr>
            <td>No Travel</td>
            <td>55 or more</td>
            <td>over 1.00</td>
            <td>over 3.0</td>
          </tr>
        </tbody>
      </table>
      <h3>Load rules</h3>
      <ul>
        <li>Wind of 55 mph or more is No Travel for any load.</li>
        <li>Wind of 45 to &lt; 55 mph with a load over 30,000 lb is No Travel.</li>
        <li>Wind of 35 to &lt; 45 mph with a load over 40,000 lb is at least Severe.</li>
      </ul>
      <h3>How routes are ranked</h3>
      <p>
        Routes are sorted ascending by No Travel miles, then Severe miles, then High miles, then
        mile-weighted average risk, then travel time. Routes with No Travel miles are blocked and
        never recommended unless all routes are blocked.
      </p>
      <button className="btn btn--primary" type="button" onClick={onClose}>
        Close
      </button>
    </dialog>
  );
}
