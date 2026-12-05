import { useAnimations, useGLTF } from "@react-three/drei";
import { useEffect, useRef } from "react";
import { LoopOnce, LoopRepeat, type Group } from "three";
import type { Pose } from "../avatar/machine";

const MODEL_URL = "/models/RobotExpressive.glb";

// RobotExpressive clip names (Quaternius, CC0).
const CLIP: Record<Pose, string> = {
  offline: "Idle",
  still: "Idle",
  walking: "Walking",
  running: "Running",
  falling: "Death",
  fallen: "Death",
};

interface Props {
  pose: Pose;
  onFallFinished: () => void;
  reducedMotion: boolean;
}

export function Avatar({ pose, onFallFinished, reducedMotion }: Props) {
  const group = useRef<Group>(null);
  const { scene, animations } = useGLTF(MODEL_URL);
  const { actions, mixer } = useAnimations(animations, group);
  const current = useRef<string | null>(null);

  useEffect(() => {
    const name = CLIP[pose];
    const next = actions[name];
    if (!next) return;
    const fade = reducedMotion ? 0 : 0.35;

    if (name === "Death") {
      next.setLoop(LoopOnce, 1);
      next.clampWhenFinished = true;
    } else {
      next.setLoop(LoopRepeat, Infinity);
    }
    if (current.current !== name) {
      next.reset().fadeIn(fade).play();
      // Arriving already fallen (e.g. page opened during an alert): skip straight to the end.
      if (pose === "fallen") next.time = next.getClip().duration;
      if (current.current) actions[current.current]?.fadeOut(fade);
      current.current = name;
    }
    // A dimmer, slower idle reads as "no live data".
    next.timeScale = pose === "offline" ? 0.4 : 1;
  }, [pose, actions, reducedMotion]);

  useEffect(() => {
    const finished = () => onFallFinished();
    mixer.addEventListener("finished", finished);
    return () => mixer.removeEventListener("finished", finished);
  }, [mixer, onFallFinished]);

  return (
    <group ref={group} dispose={null}>
      <primitive object={scene} scale={0.4} />
    </group>
  );
}

useGLTF.preload(MODEL_URL);
