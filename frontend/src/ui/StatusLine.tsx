import type { AvatarState } from "../avatar/machine";

const HEADLINE = {
  offline: "No live data",
  still: "Still",
  walking: "Walking",
  running: "Running",
  falling: "Possible fall",
  fallen: "Possible fall",
} as const;

function detail({ pose, connected, twin }: AvatarState): string {
  if (!connected) return "Can't reach the bridge. Retrying…";
  if (!twin?.device_id) return "Waiting for a device to send telemetry.";
  if (pose === "offline") return `${twin.device_id} has sent nothing for over 3 seconds.`;
  if (pose === "falling" || pose === "fallen") return `${twin.device_id} · fall alert open`;
  return `${twin.device_id} · movement estimated from the sensor`;
}

export function StatusLine({ state }: { state: AvatarState }) {
  return (
    <section className={`status status--${state.pose}`} aria-live="polite">
      <h1 className="status__headline">{HEADLINE[state.pose]}</h1>
      <p className="status__detail">{detail(state)}</p>
    </section>
  );
}
