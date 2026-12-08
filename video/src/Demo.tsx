import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Series, staticFile } from "remotion";
import manifest from "./data/manifest.json";
import { AgentWork, Boundaries, ColdStart, Cost, Escape, Intro, Llm, Outro, Surface, Syscall, Testbed, Threat, Workload } from "./scenes/Scenes";
import { C } from "./theme";

/** Extra frames after each narration segment so scenes breathe. */
export const TAIL = 24;
const SCENES: Record<string, React.FC> = {
  "01_intro": Intro,
  "02_threat": Threat,
  "03_boundaries": Boundaries,
  "04_testbed": Testbed,
  "04b_cost": Cost,
  "05_agent": AgentWork,
  "06_coldstart": ColdStart,
  "07_syscall": Syscall,
  "08_workload": Workload,
  "09_surface": Surface,
  "10_escape": Escape,
  "11_llm": Llm,
  "12_outro": Outro,
};

type Seg = { id: string; file: string; durationInFrames: number };
export const segments = (manifest as { segments: Seg[] }).segments;
export const totalFrames = segments.reduce((a, s) => a + s.durationInFrames + TAIL, 0);

/** Scene durations come from the real narration lengths in public/vo/manifest.json. */
export const Demo: React.FC = () => (
  <AbsoluteFill style={{ background: C.bg }}>
    <Series>
      {segments.map((s) => {
        const Scene = SCENES[s.id];
        return (
          <Series.Sequence key={s.id} name={s.id} durationInFrames={s.durationInFrames + TAIL}>
            <Scene />
            <Audio src={staticFile(`vo/${s.file}`)} />
          </Series.Sequence>
        );
      })}
    </Series>
  </AbsoluteFill>
);
