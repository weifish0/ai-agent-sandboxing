import React from "react";
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { C, FAMILY, FONT, ORDER, SHORT } from "../theme";

type Stat = { median: number; n?: number };

/** Animated horizontal bar chart; bars grow in sequence. */
export const Bars: React.FC<{
  title: string;
  sub?: string;
  data: Record<string, Stat | undefined>;
  unit?: string;
  digits?: number;
  log?: boolean;
  start?: number;
  width?: number;
  rowH?: number;
  only?: string[];
}> = ({ title, sub, data, unit = "", digits = 0, log = false, start = 0, width = 760, rowH = 58, only }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const rows = ORDER.filter((rt) => (only ? only.includes(rt) : true)).filter(
    (rt) => data[rt] && data[rt]!.median != null,
  );
  const vals = rows.map((rt) => data[rt]!.median);
  const max = Math.max(...vals);
  const min = log ? Math.min(...vals) / 2 : 0;
  const labelW = 230;
  const plotW = width - labelW - 150;
  const sx = (v: number) =>
    log ? ((Math.log10(v) - Math.log10(min)) / (Math.log10(max) - Math.log10(min))) * plotW : (v / max) * plotW;
  return (
    <div style={{ width, fontFamily: FONT }}>
      <div style={{ fontSize: 28, fontWeight: 700 }}>{title}</div>
      {sub ? <div style={{ fontSize: 21, color: C.muted, marginTop: 4 }}>{sub}</div> : null}
      <div style={{ marginTop: 18 }}>
        {rows.map((rt, i) => {
          const p = interpolate(frame, [(start + i * 0.12) * fps, (start + i * 0.12 + 0.9) * fps], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          });
          const v = data[rt]!.median;
          return (
            <div key={rt} style={{ display: "flex", alignItems: "center", height: rowH }}>
              <div style={{ width: labelW, textAlign: "right", paddingRight: 16, fontSize: 23, color: C.muted }}>
                {SHORT[rt]}
              </div>
              <div
                style={{
                  width: Math.max(3, sx(v) * p),
                  height: rowH - 18,
                  borderRadius: 2,
                  background: C[FAMILY[rt]],
                }}
              />
              <div style={{ marginLeft: 12, fontSize: 23, fontWeight: 700, opacity: p }}>
                {v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits })}
                {unit}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
