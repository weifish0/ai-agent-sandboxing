import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { C, MONO } from "../theme";

export type Cmd = { cmd: string; out: string; rc: number; secs: number };

/**
 * Replays a REAL captured session (video/capture/sessions.json): the command is
 * typed, then its recorded output appears after its recorded wall time
 * (compressed above 1 s so multi-second VM boots stay watchable).
 */
export const Terminal: React.FC<{
  title: string;
  cmds: Cmd[];
  start?: number; // seconds
  height?: number;
  fontSize?: number;
  highlight?: string;
}> = ({ title, cmds, start = 0, height = 520, fontSize = 24, highlight }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const CHARS_PER_SEC = 55;
  let t = start;
  const blocks: React.ReactNode[] = [];
  cmds.forEach((c, i) => {
    const typeDur = c.cmd.length / CHARS_PER_SEC;
    const wait = Math.min(c.secs, 1) + Math.max(0, Math.log10(Math.max(c.secs, 1)) * 0.8);
    const typed = Math.floor(
      interpolate(frame, [t * fps, (t + typeDur) * fps], [0, c.cmd.length], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      }),
    );
    const outVisible = frame >= (t + typeDur + wait) * fps;
    const started = frame >= t * fps;
    if (started) {
      blocks.push(
        <div key={i} style={{ marginBottom: 14 }}>
          <span style={{ color: "#7fd39b" }}>root@sandbox-lab</span>
          <span style={{ color: "#a3a7b0" }}>:~# </span>
          <span>{c.cmd.slice(0, typed)}</span>
          {!outVisible && typed < c.cmd.length ? <span style={{ background: "#e6e7ea" }}>&nbsp;</span> : null}
          {outVisible && c.out ? (
            <div
              style={{
                whiteSpace: "pre-wrap",
                wordBreak: "break-all",
                color: highlight && c.out.includes(highlight) ? "#ff8a7a" : c.rc === 0 ? "#cfd2d8" : "#f4a3a3",
                fontWeight: highlight && c.out.includes(highlight) ? 700 : 400,
              }}
            >
              {c.out}
            </div>
          ) : null}
          {outVisible ? (
            <div style={{ color: "#8b8f98", fontSize: fontSize * 0.7 }}>
              exit {c.rc} · {c.secs.toFixed(2)} s (real)
            </div>
          ) : null}
        </div>,
      );
    }
    t += typeDur + wait + 0.6;
  });
  return (
    <div
      style={{
        background: C.term,
        color: "#e6e7ea",
        border: `1px solid ${C.line}`,
        borderRadius: 6,
        overflow: "hidden",
        height,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div style={{ padding: "12px 22px", background: "#23262d", borderBottom: "1px solid #2f333b" }}>
        <div style={{ fontFamily: MONO, fontSize: 18, color: "#a3a7b0" }}>{title}</div>
      </div>
      <div
        style={{
          fontFamily: MONO,
          fontSize,
          lineHeight: 1.45,
          padding: "20px 26px",
          flex: 1,
          display: "flex",
          flexDirection: "column",
          justifyContent: "flex-end",
          overflow: "hidden",
        }}
      >
        {blocks}
      </div>
    </div>
  );
};
