import { useEffect, useRef, useState } from "react";
import type { FallAlertView } from "../avatar/machine";
import { acknowledgeAlert } from "../bridge";

const time = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export function AlertPanel({ alert }: { alert: FallAlertView }) {
  const button = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => button.current?.focus(), [alert.id]);

  async function acknowledge() {
    setBusy(true);
    setError(null);
    try {
      await acknowledgeAlert(alert.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const windows = alert.prediction_count === 1 ? "1 window" : `${alert.prediction_count} windows`;
  return (
    <section className="alert" role="alert" aria-labelledby="alert-title">
      <div className="alert__text">
        <h2 id="alert-title" className="alert__title">
          Possible fall at {time.format(new Date(alert.opened_at))}
        </h2>
        <p className="alert__body">
          The fall model flagged {windows}, peak score {alert.peak_score.toFixed(2)}. This is a
          model prediction, not a confirmed fall: check on the person.
          {alert.mode === "demo" && " Source: demo detector, for testing only."}
        </p>
        {error && <p className="alert__error">{error}</p>}
      </div>
      <button ref={button} className="alert__ack" onClick={acknowledge} disabled={busy}>
        {busy ? "Acknowledging…" : "Acknowledge"}
      </button>
    </section>
  );
}
