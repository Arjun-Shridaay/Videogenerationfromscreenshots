import React from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export type MotionType = "pop" | "slide_up" | "slide_left" | "fade";

export interface SceneItem {
  id: string;
  shot: string;
  caption_text: string;
  motion: MotionType;
  start_sec: number;
  audio_duration_sec: number;
  total_duration_sec: number;
  callout?: string;
}

export interface ReelProps {
  width: number;
  height: number;
  fps: number;
  cta?: string;
  scenes: SceneItem[];
}

const SMOOTH_BEZIER = Easing.bezier(0.22, 1, 0.36, 1);

const SceneCard: React.FC<{ scene: SceneItem; cta?: string; isLast: boolean }> = ({
  scene,
  cta,
  isLast,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const totalFrames = Math.max(1, Math.round(scene.total_duration_sec * fps));
  const enterFrames = Math.min(12, Math.floor(totalFrames / 2));

  const enterProgress = interpolate(frame, [0, enterFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: SMOOTH_BEZIER,
  });

  const driftScale = interpolate(frame, [enterFrames, totalFrames], [1.0, 1.025], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  let transform = `scale(${driftScale})`;
  let opacity = 1;

  if (scene.motion === "pop") {
    const popScale = interpolate(enterProgress, [0, 1], [0.92, 1.0]);
    transform = `scale(${popScale * driftScale})`;
  } else if (scene.motion === "slide_up") {
    const ty = interpolate(enterProgress, [0, 1], [80, 0]);
    transform = `translateY(${ty}px) scale(${driftScale})`;
  } else if (scene.motion === "slide_left") {
    const tx = interpolate(enterProgress, [0, 1], [100, 0]);
    transform = `translateX(${tx}px) scale(${driftScale})`;
  } else if (scene.motion === "fade") {
    opacity = enterProgress;
  }

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000", justifyContent: "center", alignItems: "center" }}>
      <Img
        src={staticFile(scene.shot)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "contain",
          transform,
          opacity,
        }}
      />

      {scene.callout ? (
        <div
          style={{
            position: "absolute",
            top: 40,
            right: 48,
            backgroundColor: "rgba(15, 23, 42, 0.85)",
            color: "#ffffff",
            padding: "10px 20px",
            borderRadius: 10,
            fontSize: 28,
            fontWeight: 600,
            fontFamily: "sans-serif",
          }}
        >
          {scene.callout}
        </div>
      ) : null}

      <div
        style={{
          position: "absolute",
          bottom: 44,
          left: "10%",
          right: "10%",
          textAlign: "center",
        }}
      >
        <span
          style={{
            display: "inline-block",
            backgroundColor: "rgba(0, 0, 0, 0.72)",
            color: "#ffffff",
            padding: "12px 24px",
            borderRadius: 10,
            fontSize: 34,
            fontWeight: 500,
            fontFamily: "sans-serif",
          }}
        >
          {scene.caption_text}
        </span>
      </div>

      {isLast && cta ? (
        <div
          style={{
            position: "absolute",
            top: 40,
            left: 48,
            backgroundColor: "#2563eb",
            color: "#ffffff",
            padding: "10px 22px",
            borderRadius: 10,
            fontSize: 28,
            fontWeight: 700,
            fontFamily: "sans-serif",
          }}
        >
          {cta}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

export const ReelComposition: React.FC<ReelProps> = ({ scenes, cta }) => {
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000" }}>
      {scenes.map((scene, idx) => {
        const from = Math.round(scene.start_sec * fps);
        const durationInFrames = Math.max(1, Math.round(scene.total_duration_sec * fps));
        return (
          <Sequence key={scene.id} from={from} durationInFrames={durationInFrames}>
            <SceneCard scene={scene} cta={cta} isLast={idx === scenes.length - 1} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
