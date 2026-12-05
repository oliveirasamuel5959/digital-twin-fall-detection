import { describe, expect, it } from "vitest";
import { initialAvatar, reduce, type AvatarState, type TwinSnapshot } from "./machine";

const twin = (over: Partial<TwinSnapshot> = {}): TwinSnapshot => ({
  device_id: "dev-1",
  online: true,
  activity: "walking",
  alert: null,
  ...over,
});

const alert = {
  id: "a1",
  opened_at: "2026-12-05T12:00:24+00:00",
  peak_score: 0.9,
  mode: "real" as const,
  prediction_count: 1,
};

const run = (...events: Parameters<typeof reduce>[1][]): AvatarState =>
  events.reduce(reduce, initialAvatar);

describe("avatar machine", () => {
  it("starts offline and disconnected", () => {
    expect(initialAvatar.pose).toBe("offline");
    expect(initialAvatar.connected).toBe(false);
  });

  it.each([
    ["still", "still"],
    ["unknown", "still"],
    ["walking", "walking"],
    ["running", "running"],
  ] as const)("activity %s shows pose %s", (activity, pose) => {
    expect(run({ type: "snapshot", twin: twin({ activity }) }).pose).toBe(pose);
  });

  it("is offline when the device is offline", () => {
    expect(run({ type: "snapshot", twin: twin({ online: false }) }).pose).toBe("offline");
  });

  it("is offline when the bridge connection drops", () => {
    const state = run({ type: "snapshot", twin: twin() }, { type: "disconnected" });
    expect(state.pose).toBe("offline");
    expect(state.connected).toBe(false);
  });

  it("falls when an alert opens, then lies fallen", () => {
    const falling = run({ type: "snapshot", twin: twin() }, { type: "snapshot", twin: twin({ alert }) });
    expect(falling.pose).toBe("falling");
    expect(reduce(falling, { type: "fallFinished" }).pose).toBe("fallen");
  });

  it("ignores activity while fallen", () => {
    const state = run(
      { type: "snapshot", twin: twin({ alert }) },
      { type: "fallFinished" },
      { type: "snapshot", twin: twin({ alert, activity: "running" }) },
    );
    expect(state.pose).toBe("fallen");
  });

  it("does not replay the fall when more predictions attach", () => {
    const state = run(
      { type: "snapshot", twin: twin({ alert }) },
      { type: "fallFinished" },
      { type: "snapshot", twin: twin({ alert: { ...alert, prediction_count: 3 } }) },
    );
    expect(state.pose).toBe("fallen");
  });

  it("stays fallen when the device or the bridge goes away", () => {
    const fallen = run({ type: "snapshot", twin: twin({ alert }) }, { type: "fallFinished" });
    expect(reduce(fallen, { type: "snapshot", twin: twin({ alert, online: false }) }).pose).toBe(
      "fallen",
    );
    expect(reduce(fallen, { type: "disconnected" }).pose).toBe("fallen");
  });

  it("returns to the activity once the alert is acknowledged", () => {
    const state = run(
      { type: "snapshot", twin: twin({ alert }) },
      { type: "fallFinished" },
      { type: "snapshot", twin: twin({ activity: "still" }) },
    );
    expect(state.pose).toBe("still");
  });

  it("ignores fallFinished outside a fall", () => {
    const walking = run({ type: "snapshot", twin: twin() });
    expect(reduce(walking, { type: "fallFinished" })).toBe(walking);
  });
});
