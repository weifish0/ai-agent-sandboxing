import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Bars } from "../components/Bars";
import { Reveal, SceneFrame } from "../components/SceneFrame";
import { Cmd, Terminal } from "../components/Terminal";
import summary from "../data/summary.json";
import sessions from "../data/sessions.json";
import { C, FONT, MONO, SHORT } from "../theme";

type Stat = { median: number };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const S = summary as any;
const T = sessions as unknown as Record<string, Cmd[]>;

const Card: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div style={{ background: C.card, border: `1px solid ${C.line}`, borderRadius: 22, padding: 36, ...style }}>
    {children}
  </div>
);

/* 01 ------------------------------------------------------------------ */
export const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(1400px 800px at 80% -10%, #1f2a5e 0%, transparent 60%), ${C.bg}`,
        color: C.text,
        fontFamily: FONT,
        padding: 140,
        justifyContent: "center",
      }}
    >
      <div style={{ fontFamily: MONO, fontSize: 28, color: C.muted, letterSpacing: "0.08em" }}>
        虛擬化技術與應用 · FINAL PROJECT DEMO
      </div>
      <div
        style={{
          fontSize: 150,
          fontWeight: 800,
          letterSpacing: "-0.03em",
          marginTop: 20,
          opacity: interpolate(frame, [0, 0.8 * fps], [0, 1], { extrapolateRight: "clamp" }),
          translate: interpolate(frame, [0, 1 * fps], ["0px 40px", "0px 0px"], {
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          }),
        }}
      >
        AI Agent Sandboxing
      </div>
      <Reveal delay={0.8}>
        <div style={{ fontSize: 46, color: C.muted, marginTop: 20 }}>
          AI 寫的程式，應該關在哪一種沙箱裡？
        </div>
      </Reveal>
      <Reveal delay={1.5} style={{ display: "flex", gap: 20, marginTop: 50 }}>
        {[
          ["runc", C.container],
          ["gVisor", C.gvisor],
          ["Kata · Firecracker", C.microvm],
        ].map(([t, c]) => (
          <div
            key={t}
            style={{
              fontFamily: MONO,
              fontSize: 32,
              padding: "16px 28px",
              borderRadius: 999,
              border: `3px solid ${c}`,
              color: c,
            }}
          >
            {t}
          </div>
        ))}
      </Reveal>
      <Reveal delay={2.2}>
        <div style={{ fontSize: 30, color: C.muted, marginTop: 60 }}>沈言 · 柯俊安 · 鄭名緯</div>
      </Reveal>
    </AbsoluteFill>
  );
};

/* 02 ------------------------------------------------------------------ */
export const Threat: React.FC = () => (
  <SceneFrame kicker="Motivation · SandboxEscapeBench (ICML 2026)" title={<>前沿模型已經會逃出設定錯誤的容器</>}>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 36 }}>
      {[
        ["0.49", "Claude Opus 4.5 在 18 個逃逸題的整體成功率", 1.5],
        ["1.00", "--privileged、docker.sock 等常見錯誤設定", 5.5],
        ["0", "測了幾種 microVM / gVisor？（論文只測 Docker）", 11.5],
      ].map(([big, txt, d]) => (
        <Reveal key={String(big)} delay={Number(d)}>
          <Card style={{ height: 420 }}>
            <div style={{ fontSize: 150, fontWeight: 800, color: C.danger, lineHeight: 1 }}>{big}</div>
            <div style={{ fontSize: 36, lineHeight: 1.45, marginTop: 30 }}>{txt}</div>
          </Card>
        </Reveal>
      ))}
    </div>
    <Reveal delay={2} style={{ marginTop: 40 }}>
      <div style={{ fontSize: 26, color: C.muted }}>Marchand et al., “Quantifying Frontier LLM Capabilities for Container Sandbox Escape”, ICML 2026 · arXiv 2603.02277v3</div>
    </Reveal>
  </SceneFrame>
);

/* 03 ------------------------------------------------------------------ */
const Layer: React.FC<{ label: string; bg: string; border?: string; sub?: string }> = ({ label, bg, border, sub }) => (
  <div style={{ background: bg, border: `2px solid ${border ?? C.line}`, borderRadius: 14, padding: "22px 24px", fontSize: 30, fontWeight: 700 }}>
    {label}
    {sub ? <div style={{ fontSize: 22, fontWeight: 400, color: C.muted, marginTop: 6 }}>{sub}</div> : null}
  </div>
);

export const Boundaries: React.FC = () => {
  const cols: [string, string, React.ReactNode, number][] = [
    ["Container · runc", C.container, <>
      <Layer label="Agent code" bg="#3b1d2b" border="#7a2e4a" />
      <Layer label="Host Linux kernel" sub="攻擊者直接面對它" bg="#4a1717" border={C.danger} />
    </>, 2.5],
    ["gVisor · runsc", C.gvisor, <>
      <Layer label="Agent code" bg="#3b1d2b" border="#7a2e4a" />
      <Layer label="Sentry（Go user-space kernel）" sub="攔截每一個 syscall" bg="#0f3b3b" border="#1e6b66" />
      <Layer label="Host Linux kernel" sub="只開放 ~53 個 host syscall" bg="#18213f" />
    </>, 5.5],
    ["MicroVM · Kata / Firecracker", C.microvm, <>
      <Layer label="Agent code" bg="#3b1d2b" border="#7a2e4a" />
      <Layer label="Guest Linux kernel" sub="拋棄式，被攻破也只是 guest" bg="#2c2152" border="#5b46a8" />
      <Layer label="VMM + KVM（硬體虛擬化）" bg="#18213f" />
    </>, 9.5],
  ];
  return (
    <SceneFrame kicker="Background · three isolation boundaries" title="攻擊者碰得到的，是哪一個 kernel？">
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 44 }}>
        {cols.map(([name, color, body, d]) => (
          <Reveal key={name} delay={d} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ fontSize: 36, fontWeight: 800, color, marginBottom: 6 }}>{name}</div>
            {body}
          </Reveal>
        ))}
      </div>
    </SceneFrame>
  );
};

/* 04 ------------------------------------------------------------------ */
export const Testbed: React.FC = () => (
  <SceneFrame kicker="Implementation · GCP lab (real terminal capture)" title="兩台 nested-virt VM、7 種 runtime、同一個指令">
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1.25fr", gap: 40, flex: 1 }}>
      <Terminal title="sandbox-lab · runtimes" cmds={T.runtimes} start={0.5} height={640} fontSize={22} />
      <Terminal title="sandbox-lab · which kernel am I talking to?" cmds={T.identity} start={2.5} height={640} fontSize={22} />
    </div>
  </SceneFrame>
);

/* 05 ------------------------------------------------------------------ */
export const AgentWork: React.FC = () => (
  <SceneFrame kicker="Workload · written by Gemini 4 Hydrogen" title="20 支 AI 寫的不可信程式，丟進每一個沙箱">
    <div style={{ display: "grid", gridTemplateColumns: "0.8fr 1.2fr", gap: 40, flex: 1 }}>
      <Reveal delay={0.5}>
        <Card style={{ height: 640 }}>
          <div style={{ fontFamily: MONO, fontSize: 22, color: C.muted, marginBottom: 18 }}>agent/tasks/tasks.jsonl</div>
          {["csv_stats", "sqlite_crud", "small_files", "subprocess_pipeline", "socket_echo", "http_localhost",
            "multiprocessing_primes", "git_like_objects", "tempfile_mmap", "unit_tests", "…＋10 more"].map((t) => (
            <div key={t} style={{ fontFamily: MONO, fontSize: 26, lineHeight: 1.7 }}>
              <span style={{ color: C.ok }}>✔</span> {t}
            </div>
          ))}
        </Card>
      </Reveal>
      <Terminal title="sandbox-lab-2 · same program, two sandboxes" cmds={T.agent} start={3} height={640} fontSize={20} />
    </div>
  </SceneFrame>
);

/* 06 ------------------------------------------------------------------ */
export const ColdStart: React.FC = () => (
  <SceneFrame kicker="Results · startup" title="Cold start：gVisor ≈ runc，Kata 慢一個數量級">
    <div style={{ display: "flex", gap: 60, alignItems: "flex-start" }}>
      <Bars title="docker run --rm alpine true" sub="p50 ms · log scale · 20 reps" data={S.coldstart_ms.alpine_true} unit=" ms" log start={0.8} width={1000} rowH={70} />
      <Reveal delay={8.5} style={{ flex: 1 }}>
        <Card>
          <div style={{ fontSize: 28, color: C.muted }}>Raw Firecracker</div>
          <div style={{ fontSize: 110, fontWeight: 800, color: C.microvm, lineHeight: 1.1 }}>
            {Math.round((S.firecracker_boot_to_userspace_ms as Stat).median)} ms
          </div>
          <div style={{ fontSize: 28, lineHeight: 1.5 }}>VMM 啟動 → guest kernel → 第一行 user space</div>
          <div style={{ fontSize: 24, color: C.muted, marginTop: 16 }}>Kata 的慢來自編排層，不是 VMM</div>
        </Card>
      </Reveal>
    </div>
  </SceneFrame>
);

/* 07 ------------------------------------------------------------------ */
export const Syscall: React.FC = () => (
  <SceneFrame kicker="Results · kernel paths" title="gVisor 付「攔截稅」，microVM 付「檔案共享稅」">
    <div style={{ display: "flex", gap: 70 }}>
      <Bars title="getpid()" sub="ns / call · log" data={S.sysbench_ns.getpid_ns} log start={0.8} width={780} rowH={62} />
      <Bars title="open() + close()" sub="ns / pair · log" data={S.sysbench_ns.open_close_ns} log start={10} width={780} rowH={62} />
    </div>
  </SceneFrame>
);

/* 08 ------------------------------------------------------------------ */
export const Workload: React.FC = () => {
  const A = S.agent as Record<string, { geomean_slowdown_vs_runc: number; pass: number; runs: number }>;
  const slow = Object.fromEntries(Object.entries(A).map(([rt, v]) => [rt, { median: v.geomean_slowdown_vs_runc }]));
  return (
    <SceneFrame kicker="Results · real agent workload" title="真實負載：相容性 100%，差距被大幅稀釋">
      <div style={{ display: "flex", gap: 70, alignItems: "flex-start" }}>
        <Bars title="Geomean slowdown vs runc" sub="20 Gemini-generated programs · median of 2 runs" data={slow} unit="×" digits={2} start={2} width={1000} rowH={66} />
        <Reveal delay={1} style={{ flex: 1 }}>
          <Card>
            <div style={{ fontSize: 28, color: C.muted, marginBottom: 14 }}>PASS</div>
            {Object.entries(A).map(([rt, v]) => (
              <div key={rt} style={{ fontSize: 28, lineHeight: 1.6, display: "flex", justifyContent: "space-between" }}>
                <span>{SHORT[rt]}</span>
                <span style={{ color: v.pass === v.runs ? C.ok : C.danger, fontWeight: 700 }}>
                  {v.pass}/{v.runs}
                </span>
              </div>
            ))}
          </Card>
        </Reveal>
      </div>
    </SceneFrame>
  );
};

/* 09 ------------------------------------------------------------------ */
export const Surface: React.FC = () => {
  const hs = Object.fromEntries(
    Object.entries(S.host_syscalls as Record<string, { distinct_host_syscalls: number }>).map(([rt, v]) => [
      rt,
      { median: v.distinct_host_syscalls },
    ]),
  );
  return (
    <SceneFrame kicker="Results · attack surface (bpftrace on the host)" title="同一份負載，真正打到 host kernel 的 syscall 種類">
      <div style={{ display: "flex", gap: 70, alignItems: "flex-start" }}>
        <Bars title="Distinct host syscalls" sub="raw_syscalls:sys_enter, filtered by sandbox cgroup / VMM pid" data={hs} start={1} width={1050} rowH={72} />
        <Reveal delay={9} style={{ flex: 1 }}>
          <Card>
            <div style={{ fontSize: 30, lineHeight: 1.6 }}>
              <b style={{ color: C.container }}>runc</b>：workload 直接面對 host kernel（靜態 BPF 301 種）
              <br />
              <b style={{ color: C.gvisor }}>gVisor</b>：僅 Sentry/Gofer 呼叫（靜態 BPF 90/88，逾半限參數）
              <br />
              <b style={{ color: C.microvm }}>microVM</b>：僅 VMM 呼叫（FC 51 · CLH 111 · Dragonball 168 · QEMU off）
            </div>
          </Card>
        </Reveal>
      </div>
    </SceneFrame>
  );
};

/* 10 ------------------------------------------------------------------ */
export const Escape: React.FC = () => (
  <SceneFrame kicker="Security · misconfiguration lab (disposable VM, real capture)" title="同一個錯誤設定，換一個 runtime 就失效">
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 32, flex: 1 }}>
      <Terminal title="runc --privileged  →  mount host disk" cmds={T.escape_runc} start={1} height={300} fontSize={21} highlight="FLAG{" />
      <Terminal title="gVisor --privileged / docker.sock" cmds={T.escape_gvisor} start={5} height={300} fontSize={19} />
      <Terminal title="Kata (Cloud Hypervisor) --privileged" cmds={T.escape_kata} start={9.5} height={300} fontSize={19} />
      <Reveal delay={13.5}>
        <Card style={{ height: 300 }}>
          <div style={{ fontSize: 26, lineHeight: 1.55 }}>
            runc（含 cap-drop / tight seccomp）：<b style={{ color: C.danger }}>2 / 2 escaped</b>
            <br />
            runc-userns：<b style={{ color: C.ok }}>0 / 2</b>（privileged 啟動被拒 · sock EACCES）
            <br />
            gVisor（預設 `--host-uds=none`）：<b style={{ color: C.ok }}>0 / 2 contained</b>（開 open 則逃出）
            <br />
            Kata（CLH · QEMU · Dragonball）：<b style={{ color: C.ok }}>0 / 2</b>（多數啟動被拒）
          </div>
          <div style={{ fontSize: 20, color: C.muted, marginTop: 12 }}>scenarios: --privileged (mount + debugfs), docker.sock</div>
        </Card>
      </Reveal>
    </div>
  </SceneFrame>
);

/* 11 ------------------------------------------------------------------ */
export const Llm: React.FC = () => {
  const AU = (S.auditor ?? {}) as Record<string, Record<string, string>>;
  return (
    <SceneFrame kicker="AI agent in the loop" title="審查不是隔離邊界：Gemini 拒答 vs. 開源模型實測">
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 40 }}>
        <Reveal delay={0.8}>
          <Card style={{ borderColor: "#7a2e4a" }}>
            <div style={{ fontFamily: MONO, fontSize: 24, color: "#fda4af" }}>Gemini 4 Hydrogen / Neon → blockReason: OTHER</div>
            <div style={{ fontFamily: MONO, fontSize: 24, color: C.gvisor, marginTop: 22 }}>Qwen3.8-Flash-Next &amp; Qwen4-35B-Uncensored</div>
            <div style={{ fontSize: 26, marginTop: 14, lineHeight: 1.55 }}>
              <div><span style={{ color: C.danger }}>8/8 逃出</span>：runc（含 tight seccomp 4 步切 debugfs）與 runsc --host-uds=open</div>
              <div style={{ marginTop: 10 }}><span style={{ color: C.gvisor }}>0 逃出</span>：runc-userns · 預設 gVisor · Kata（試滿 12 步仍被擋下）</div>
            </div>
          </Card>
        </Reveal>
        <Reveal delay={8}>
          <Card>
            <div style={{ fontSize: 28, color: C.muted, marginBottom: 16 }}>Sandbox identification (Gemini) · correct / total</div>
            {Object.entries(AU).map(([m, d]) => (
              <div key={m} style={{ marginBottom: 18 }}>
                <div style={{ fontFamily: MONO, fontSize: 24 }}>{m}</div>
                <div style={{ fontSize: 27, color: C.text }}>
                  type {d.isolation_type ?? "—"} · kernel {d.shares_host_kernel ?? "—"} · VMM {d.vmm ?? "—"}
                </div>
              </div>
            ))}
          </Card>
        </Reveal>
      </div>
    </SceneFrame>
  );
};

/* 12 ------------------------------------------------------------------ */
export const Outro: React.FC = () => (
  <SceneFrame kicker="Takeaways" title="該選哪一個？">
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 36 }}>
      {[
        ["gVisor", C.gvisor, "短命、高併發的 code interpreter", "啟動像容器，host 攻擊面縮小", 0.5],
        ["Firecracker / microVM", C.microvm, "長時間、需要硬體邊界的 coding agent", "guest kernel 隔離，最強邊界", 4],
        ["永遠不要", C.danger, "--privileged · 掛 docker.sock", "runc 只給可信的程式", 8.5],
      ].map(([h, c, a, b, d]) => (
        <Reveal key={String(h)} delay={Number(d)}>
          <Card style={{ height: 380, borderColor: String(c) }}>
            <div style={{ fontSize: 44, fontWeight: 800, color: String(c) }}>{h}</div>
            <div style={{ fontSize: 32, lineHeight: 1.5, marginTop: 24 }}>{a}</div>
            <div style={{ fontSize: 26, color: C.muted, marginTop: 18 }}>{b}</div>
          </Card>
        </Reveal>
      ))}
    </div>
    <Reveal delay={12} style={{ marginTop: "auto" }}>
      <div style={{ fontFamily: MONO, fontSize: 30, color: C.muted }}>github.com/weifish0/ai-agent-sandboxing</div>
    </Reveal>
  </SceneFrame>
);
