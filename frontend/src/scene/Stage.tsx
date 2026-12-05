import { ContactShadows, Grid } from "@react-three/drei";
import { Canvas, useFrame } from "@react-three/fiber";
import { Suspense, useRef } from "react";
import { Color, type Group, type HemisphereLight } from "three";
import type { Pose } from "../avatar/machine";
import { Avatar } from "./Avatar";

const ROOM = new Color("#dce3e9");
const ALARM = new Color("#e9c4c1");
const CELL = 0.5;

// Floor speed (m/s) so the avatar walks over ground instead of in place.
const SPEED: Partial<Record<Pose, number>> = { walking: 1.1, running: 3.2 };

function Floor({ pose, reducedMotion }: { pose: Pose; reducedMotion: boolean }) {
  const floor = useRef<Group>(null);
  useFrame((_, delta) => {
    if (!floor.current || reducedMotion) return;
    // The robot faces +z, so the ground slides towards -z under it.
    floor.current.position.z = (floor.current.position.z - (SPEED[pose] ?? 0) * delta) % CELL;
  });
  return (
    <group ref={floor}>
      <Grid
        infiniteGrid
        cellSize={CELL}
        sectionSize={CELL * 4}
        cellColor="#b4c0ca"
        sectionColor="#97a6b2"
        fadeDistance={14}
        fadeStrength={1.5}
      />
    </group>
  );
}

function Lighting({ alarm }: { alarm: boolean }) {
  const sky = useRef<HemisphereLight>(null);
  useFrame(({ scene }, delta) => {
    // The room itself carries the alert: its light warms to red while a fall alert is open.
    const target = alarm ? ALARM : ROOM;
    const k = Math.min(1, delta * 3);
    (scene.background as Color).lerp(target, k);
    sky.current?.color.lerp(alarm ? new Color("#ffb3ad") : new Color("#ffffff"), k);
  });
  return (
    <>
      <hemisphereLight ref={sky} args={["#ffffff", "#8796a3", 2.2]} />
      <directionalLight position={[3, 6, 4]} intensity={1.6} />
    </>
  );
}

interface Props {
  pose: Pose;
  onFallFinished: () => void;
  reducedMotion: boolean;
}

export function Stage({ pose, onFallFinished, reducedMotion }: Props) {
  const alarm = pose === "falling" || pose === "fallen";
  return (
    <Canvas
      camera={{ position: [3.6, 2.2, 5.2], fov: 38 }}
      onCreated={({ scene, camera }) => {
        scene.background = ROOM.clone();
        camera.lookAt(0, 0.8, 0);
      }}
      aria-hidden="true"
    >
      <Lighting alarm={alarm} />
      <Floor pose={pose} reducedMotion={reducedMotion} />
      <ContactShadows opacity={0.35} scale={6} blur={2.4} far={2} />
      <Suspense fallback={null}>
        <Avatar pose={pose} onFallFinished={onFallFinished} reducedMotion={reducedMotion} />
      </Suspense>
    </Canvas>
  );
}
