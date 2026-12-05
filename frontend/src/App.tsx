import { useCallback, useSyncExternalStore } from "react";
import { useAvatar } from "./bridge";
import { Stage } from "./scene/Stage";
import { AlertPanel } from "./ui/AlertPanel";
import { StatusLine } from "./ui/StatusLine";

const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
const subscribeMotion = (cb: () => void) => {
  motionQuery.addEventListener("change", cb);
  return () => motionQuery.removeEventListener("change", cb);
};

export function App() {
  const [state, dispatch] = useAvatar();
  const reducedMotion = useSyncExternalStore(subscribeMotion, () => motionQuery.matches);
  const onFallFinished = useCallback(() => dispatch({ type: "fallFinished" }), [dispatch]);
  const alert = state.twin?.alert;

  return (
    <main className="twin">
      <Stage pose={state.pose} onFallFinished={onFallFinished} reducedMotion={reducedMotion} />
      {alert && <AlertPanel alert={alert} />}
      <StatusLine state={state} />
    </main>
  );
}
