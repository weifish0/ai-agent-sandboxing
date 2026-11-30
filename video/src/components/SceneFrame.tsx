import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { C, FONT, MONO } from "../theme";

/** Shared scene chrome: background, kicker, headline, fade in/out. */
export const SceneFrame: React.FC<{
  kicker: string;
  title: React.ReactNode;
  children?: React.ReactNode;
}> = ({ kicker, title, children }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(1200px 700px at 85% -10%, #1b2552 0%, transparent 60%), ${C.bg}`,
        color: C.text,
        fontFamily: FONT,
        padding: "96px 120px 90px",
        opacity: interpolate(frame, [0, 0.4 * fps, durationInFrames - 0.4 * fps, durationInFrames], [0, 1, 1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
      }}
    >
      <div style={{ fontFamily: MONO, fontSize: 26, letterSpacing: "0.08em", color: C.muted, textTransform: "uppercase" }}>
        {kicker}
      </div>
      <div
        style={{
          fontSize: 64,
          fontWeight: 900,
          lineHeight: 1.15,
          marginTop: 18,
          translate: interpolate(frame, [0, 0.6 * fps], ["0px 24px", "0px 0px"], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          }),
        }}
      >
        {title}
      </div>
      <div style={{ flex: 1, display: "flex", flexDirection: "column", marginTop: 44, minHeight: 0 }}>{children}</div>
    </AbsoluteFill>
  );
};

/** Fade + rise for an element that appears `delay` seconds into the scene. */
export const Reveal: React.FC<{ delay: number; children: React.ReactNode; style?: React.CSSProperties }> = ({
  delay,
  children,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <div
      style={{
        ...style,
        opacity: interpolate(frame, [delay * fps, (delay + 0.5) * fps], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
        translate: interpolate(frame, [delay * fps, (delay + 0.6) * fps], ["0px 20px", "0px 0px"], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: Easing.bezier(0.16, 1, 0.3, 1),
        }),
      }}
    >
      {children}
    </div>
  );
};
