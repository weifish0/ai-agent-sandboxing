import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { C, FONT, SERIF } from "../theme";

/** Shared scene chrome, mirroring a deck slide: section label, serif headline, footer rule, fade in/out. */
export const SceneFrame: React.FC<{
  /** "4 · 效能 · 啟動": the number is set in the accent colour like the deck's running header. */
  section: string;
  title: React.ReactNode;
  children?: React.ReactNode;
}> = ({ section, title, children }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const [no, ...rest] = section.split(" · ");
  return (
    <AbsoluteFill
      style={{
        background: C.bg,
        color: C.text,
        fontFamily: FONT,
        padding: "80px 120px 128px",
        opacity: interpolate(frame, [0, 0.4 * fps, durationInFrames - 0.4 * fps, durationInFrames], [0, 1, 1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
      }}
    >
      <div style={{ display: "flex", gap: 16, alignItems: "baseline", fontSize: 24, color: C.muted }}>
        <span style={{ fontFamily: SERIF, fontWeight: 700, color: C.accent, fontSize: 26 }}>{no}</span>
        <span>{rest.join(" · ")}</span>
      </div>
      <div
        style={{
          fontFamily: SERIF,
          fontSize: 60,
          fontWeight: 700,
          lineHeight: 1.25,
          marginTop: 22,
          translate: interpolate(frame, [0, 0.6 * fps], ["0px 24px", "0px 0px"], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          }),
        }}
      >
        {title}
      </div>
      <div style={{ flex: 1, display: "flex", flexDirection: "column", marginTop: 40, minHeight: 0 }}>{children}</div>
      <Footer />
    </AbsoluteFill>
  );
};

export const Footer: React.FC = () => (
  <div
    style={{
      position: "absolute",
      left: 120,
      right: 120,
      bottom: 44,
      paddingTop: 16,
      borderTop: `1px solid ${C.line}`,
      display: "flex",
      justifyContent: "space-between",
      fontSize: 20,
      color: C.muted,
    }}
  >
    <span>AI Agent Sandboxing · 虛擬化技術與應用</span>
    <span>Demo</span>
  </div>
);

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
