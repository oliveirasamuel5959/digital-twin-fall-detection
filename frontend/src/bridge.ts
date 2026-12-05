// Talks to the bridge: one SSE stream of twin snapshots in, fall alert acknowledgements out.
import { useEffect, useReducer } from "react";
import { initialAvatar, reduce, type AvatarEvent, type AvatarState, type TwinSnapshot } from "./avatar/machine";

export function useAvatar(): [AvatarState, (event: AvatarEvent) => void] {
  const [state, dispatch] = useReducer(reduce, initialAvatar);

  useEffect(() => {
    // EventSource reconnects by itself; every reconnect starts with a fresh snapshot.
    const source = new EventSource("/api/events");
    source.addEventListener("twin", (message) => {
      dispatch({ type: "snapshot", twin: JSON.parse((message as MessageEvent).data) as TwinSnapshot });
    });
    source.onerror = () => dispatch({ type: "disconnected" });
    return () => source.close();
  }, []);

  return [state, dispatch];
}

export async function acknowledgeAlert(alertId: string): Promise<void> {
  const response = await fetch(`/api/alerts/${encodeURIComponent(alertId)}/ack`, { method: "POST" });
  if (!response.ok) throw new Error(`The bridge refused the acknowledgement (HTTP ${response.status}).`);
}
