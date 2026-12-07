import React from "react";
import { Composition } from "remotion";
import { ReelComposition, ReelProps } from "./ReelComposition";

const defaultProps: ReelProps = {
  width: 1920,
  height: 1080,
  fps: 30,
  cta: "packowiz.com",
  scenes: [],
};

export const RemotionRoot: React.FC = () => {
  const totalFrames = Math.max(
    1,
    defaultProps.scenes.reduce(
      (sum, s) => sum + Math.round(s.total_duration_sec * defaultProps.fps),
      0
    ) || 300
  );

  return (
    <Composition
      id="ReelComposition"
      component={ReelComposition}
      durationInFrames={totalFrames}
      fps={defaultProps.fps}
      width={defaultProps.width}
      height={defaultProps.height}
      defaultProps={defaultProps}
    />
  );
};
