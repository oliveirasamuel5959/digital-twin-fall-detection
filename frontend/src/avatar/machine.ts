// Avatar state machine (spec/07). Pure: the bridge owns the truth, this only decides the pose.

export type Activity = "unknown" | "still" | "walking" | "running";

export interface FallAlertView {
  id: string;
  opened_at: string;
  peak_score: number;
  mode: "demo" | "real";
  prediction_count: number;
}

/** One snapshot from the bridge's SSE stream. */
export interface TwinSnapshot {
  device_id: string | null;
  online: boolean;
  activity: Activity;
  alert: FallAlertView | null;
}

export type Pose = "offline" | "still" | "walking" | "running" | "falling" | "fallen";

export interface AvatarState {
  pose: Pose;
  connected: boolean;
  twin: TwinSnapshot | null;
}

export type AvatarEvent =
  | { type: "snapshot"; twin: TwinSnapshot }
  | { type: "disconnected" }
  | { type: "fallFinished" };

export const initialAvatar: AvatarState = { pose: "offline", connected: false, twin: null };

function poseFor(previous: Pose, twin: TwinSnapshot | null, connected: boolean): Pose {
  // An open fall alert wins over everything, including losing the device or the bridge.
  if (twin?.alert) return previous === "falling" || previous === "fallen" ? previous : "falling";
  if (!connected || !twin?.online) return "offline";
  return twin.activity === "unknown" ? "still" : twin.activity;
}

export function reduce(state: AvatarState, event: AvatarEvent): AvatarState {
  switch (event.type) {
    case "snapshot":
      return { connected: true, twin: event.twin, pose: poseFor(state.pose, event.twin, true) };
    case "disconnected":
      return { ...state, connected: false, pose: poseFor(state.pose, state.twin, false) };
    case "fallFinished":
      return state.pose === "falling" ? { ...state, pose: "fallen" } : state;
  }
}
