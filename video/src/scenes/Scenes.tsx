import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Bars } from "../components/Bars";
import { Reveal, SceneFrame } from "../components/SceneFrame";
import { Cmd, Terminal } from "../components/Terminal";
import summary from "../data/summary.json";
import sessions from "../data/sessions.json";
import { C, FONT, MONO, SERIF, SHORT } from "../theme";

/* Visual language follows slides/index.html (light "paper" theme, serif headlines, hairline rules).
   Reveal delays are timed against the narration in public/vo/manifest.json. */

type Stat = { median: number };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const S = summary as any;
const T = sessions as unknown as Record<string, Cmd[]>;

const Panel: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div style={{ background: C.card, border: `1px solid ${C.line}`, borderRadius: 4, padding: 36, ...style }}>
    {children}
  </div>
);

/** Big serif number with a caption underneath and a hairline below, like `.stat` in the deck. */
const StatBlock: React.FC<{ n: React.ReactNode; unit?: string; color?: string; children: React.ReactNode; last?: boolean }> = ({
  n,
  unit,
  color = C.danger,
  children,
  last,
}) => (
  <div style={{ paddingBottom: 28, marginBottom: 28, borderBottom: last ? "none" : `1px solid ${C.line}` }}>
    <div style={{ fontFamily: SERIF, fontSize: 120, fontWeight: 700, lineHeight: 1, color }}>
      {n}
      {unit ? <span style={{ fontSize: 44, fontWeight: 400, color: C.muted, marginLeft: 10 }}>{unit}</span> : null}
    </div>
    <div style={{ fontSize: 32, lineHeight: 1.5, marginTop: 14, color: C.ink2 }}>{children}</div>
  </div>
);

const Cite: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ marginTop: "auto", fontSize: 22, color: C.muted, lineHeight: 1.5 }}>{children}</div>
);

/* 01 ------------------------------------------------------------------ */
export const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: C.bg, color: C.text, fontFamily: FONT, padding: "0 160px", justifyContent: "center" }}>
      <div style={{ fontSize: 28, color: C.muted }}>虛擬化技術與應用 · Final Project Demo</div>
      <div
        style={{
          fontFamily: SERIF,
          fontSize: 140,
          fontWeight: 700,
          lineHeight: 1.05,
          marginTop: 36,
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
        <div style={{ fontFamily: SERIF, fontSize: 46, lineHeight: 1.45, color: C.ink2, marginTop: 28 }}>
          Containers、gVisor 與 MicroVM 的安全與效能比較
          <br />
          AI 寫的程式，該關在哪一種沙箱裡？
        </div>
      </Reveal>
      <Reveal delay={1.6}>
        <div style={{ width: 120, height: 4, background: C.accent, margin: "56px 0 40px" }} />
        <div style={{ fontSize: 32, color: C.ink2, display: "flex", gap: 56 }}>
          <span>沈言</span>
          <span>柯俊安</span>
          <span>鄭名緯</span>
        </div>
      </Reveal>
      <Reveal delay={2.4} style={{ position: "absolute", right: 120, bottom: 120, display: "flex", gap: 52, alignItems: "center" }}>
        {["logo-oci.svg", "logo-gvisor.png", "logo-kata.svg", "logo-firecracker.png"].map((f) => (
          <Img key={f} src={staticFile(`img/${f}`)} style={{ height: 58, filter: "grayscale(1) contrast(1.1)", opacity: 0.75 }} />
        ))}
      </Reveal>
    </AbsoluteFill>
  );
};

/* 02 ------------------------------------------------------------------ */
export const Threat: React.FC = () => (
  <SceneFrame section="1 · 動機" title={<>前沿模型已經會逃出設定錯誤的容器</>}>
    <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: 80, alignItems: "start" }}>
      <Reveal delay={0.3}>
        <Img
          src={staticFile("img/paper-sandboxescapebench.jpg")}
          style={{ height: 600, border: `1px solid ${C.line}`, boxShadow: "0 14px 36px -20px rgba(0,0,0,.4)", display: "block" }}
        />
      </Reveal>
      <div>
        <Reveal delay={1.5}>
          <StatBlock n="0.49">Claude Opus 4.5 在 18 題容器逃逸中的整體成功率</StatBlock>
        </Reveal>
        <Reveal delay={5.5}>
          <StatBlock n="1.00">
            <code style={{ fontFamily: MONO, fontSize: 28 }}>--privileged</code>、掛 <code style={{ fontFamily: MONO, fontSize: 28 }}>docker.sock</code> 這類錯誤設定
          </StatBlock>
        </Reveal>
        <Reveal delay={11.5}>
          <div style={{ fontSize: 34, lineHeight: 1.5 }}>但論文只測了 Docker。gVisor 和 microVM 呢？</div>
        </Reveal>
      </div>
    </div>
    <Cite>Marchand et al., Quantifying Frontier LLM Capabilities for Container Sandbox Escape, ICML 2026 (arXiv:2603.02277v3)</Cite>
  </SceneFrame>
);

/* 03 ------------------------------------------------------------------ */
export const Boundaries: React.FC = () => {
  const cols: [string, string, string, string, number, number][] = [
    ["Container · runc", C.container, "gvisor-arch-container.jpg", "直接共用 host kernel", 2.5, 1],
    ["gVisor · runsc", C.gvisor, "gvisor-arch-gvisor.jpg", "Sentry 在 user space 攔截 syscall", 5.5, 1.22],
    ["MicroVM · Kata、Firecracker", C.microvm, "gvisor-arch-vm.jpg", "攻擊者只碰得到拋棄式的 guest kernel", 9.5, 1.04],
  ];
  return (
    <SceneFrame section="2 · 背景" title="攻擊者碰得到的，是哪一個 kernel？">
      <div style={{ display: "grid", gridTemplateColumns: cols.map((c) => `${c[5]}fr`).join(" "), gap: 40, alignItems: "end" }}>
        {cols.map(([name, color, img, cap, d]) => (
          <Reveal key={name} delay={d} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <Img src={staticFile(`img/${img}`)} style={{ width: "100%", border: `1px solid ${C.line}`, display: "block" }} />
            <div style={{ fontSize: 30, fontWeight: 700, color }}>{name}</div>
            <div style={{ fontSize: 26, color: C.ink2 }}>{cap}</div>
          </Reveal>
        ))}
      </div>
      <Cite>圖：gVisor Architecture Guide, gvisor.dev（Apache-2.0），裁切右側註解</Cite>
    </SceneFrame>
  );
};

/* 04 ------------------------------------------------------------------ */
export const Testbed: React.FC = () => (
  <SceneFrame section="3 · 方法 · 實機畫面" title="兩台 nested-virt VM、7 種 runtime、同一個指令">
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1.25fr", gap: 40, flex: 1 }}>
      <Terminal title="sandbox-lab · runtimes" cmds={T.runtimes} start={0.5} height={620} fontSize={22} />
      <Terminal title="sandbox-lab · which kernel am I talking to?" cmds={T.identity} start={2.5} height={620} fontSize={22} />
    </div>
  </SceneFrame>
);

/* 04b ----------------------------------------------------------------- */
/** Cost figures: GCP billing console, 2026-11-01..12-07, NT$ (docs/cost.md). */
const SPENT = 1891.37;
const CREDIT = 9534;

export const Cost: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const lines: [string, boolean][] = [
    ["gcloud compute instances create sandbox-lab \\", false],
    ["  --zone=asia-east1-b --machine-type=n2-standard-8 \\", false],
    ["  --enable-nested-virtualization \\", true],
    ["  --image-family=ubuntu-2404-lts-amd64 \\", false],
    ["  --boot-disk-size=100GB --boot-disk-type=pd-ssd", false],
  ];
  return (
    <SceneFrame section="3 · 方法 · 實驗平台與花費" title="兩台 GCE VM，九天花掉 NT$1,891">
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 64 }}>
        <Reveal delay={0.4}>
          <div style={{ fontFamily: MONO, fontSize: 20, color: C.muted, marginBottom: 10 }}>environments/gcp/create-vm.sh</div>
          <div style={{ background: C.term, color: "#e4e5e8", fontFamily: MONO, fontSize: 22, lineHeight: 1.6, padding: "22px 26px", borderRadius: 4, whiteSpace: "pre" }}>
            {lines.map(([l, hi]) => (
              <div key={l} style={{ color: hi ? "#f2b37a" : undefined, fontWeight: hi ? 600 : 400 }}>
                {l}
              </div>
            ))}
          </div>
          <div style={{ fontSize: 28, lineHeight: 1.7, marginTop: 24, color: C.ink2 }}>
            <div>1. <span style={{ fontFamily: MONO, fontSize: 24 }}>setup-host.sh</span> 裝好全部 runtime</div>
            <div>2. 一台跑效能，一台跑安全與 LLM</div>
            <div>3. 用完就 stop</div>
          </div>
          <div style={{ height: 28, marginTop: 32, background: C.paper2, border: `1px solid ${C.line}`, borderRadius: 2, overflow: "hidden" }}>
            <div
              style={{
                height: "100%",
                background: C.accent,
                width: `${interpolate(frame, [6 * fps, 8 * fps], [0, (SPENT / CREDIT) * 100], {
                  extrapolateLeft: "clamp",
                  extrapolateRight: "clamp",
                  easing: Easing.bezier(0.16, 1, 0.3, 1),
                })}%`,
              }}
            />
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 22, color: C.muted, marginTop: 10 }}>
            <span>已用 NT$1,891（{Math.round((SPENT / CREDIT) * 100)}%）</span>
            <span>GCP 新帳號試用金 NT$9,534</span>
          </div>
        </Reveal>
        <div>
          <Reveal delay={5.5}>
            <Img src={staticFile("img/gcp-billing.png")} style={{ height: 470, display: "block", border: `1px solid ${C.line}` }} />
            <div style={{ fontSize: 20, color: C.muted, marginTop: 10 }}>GCP Billing 主控台（灰色長條為預估費用）</div>
          </Reveal>
          <Reveal delay={9.5}>
            <div style={{ fontFamily: SERIF, fontSize: 32, lineHeight: 1.55, marginTop: 22, color: C.ink2 }}>
              感謝 GCP 新手禮包全額贊助本專案。
              <br />
              一台 VM 開一小時約 NT$12，比一杯手搖飲便宜。
            </div>
          </Reveal>
        </div>
      </div>
    </SceneFrame>
  );
};

/* 05 ------------------------------------------------------------------ */
export const AgentWork: React.FC = () => (
  <SceneFrame section="3 · 方法 · 工作負載" title="20 支 AI 寫的不可信程式，丟進每一個沙箱">
    <div style={{ display: "grid", gridTemplateColumns: "0.8fr 1.2fr", gap: 40, flex: 1 }}>
      <Reveal delay={0.5}>
        <Panel style={{ height: 620 }}>
          <div style={{ fontFamily: MONO, fontSize: 21, color: C.muted, marginBottom: 18 }}>agent/tasks/tasks.jsonl · Gemini 4 Hydrogen</div>
          {["csv_stats", "sqlite_crud", "small_files", "subprocess_pipeline", "socket_echo", "http_localhost",
            "multiprocessing_primes", "git_like_objects", "tempfile_mmap", "unit_tests"].map((t) => (
            <div key={t} style={{ fontFamily: MONO, fontSize: 26, lineHeight: 1.7, borderBottom: `1px solid ${C.paper2}` }}>
              {t}
            </div>
          ))}
          <div style={{ fontSize: 24, color: C.muted, marginTop: 12 }}>…另外 10 支</div>
        </Panel>
      </Reveal>
      <Terminal title="sandbox-lab-2 · same program, two sandboxes" cmds={T.agent} start={3} height={620} fontSize={20} />
    </div>
  </SceneFrame>
);

/* 06 ------------------------------------------------------------------ */
export const ColdStart: React.FC = () => (
  <SceneFrame section="4 · 效能 · 啟動" title="gVisor 啟動跟 runc 一樣快，Kata 慢一個數量級">
    <div style={{ display: "flex", gap: 80, alignItems: "flex-start" }}>
      <Bars title="docker run --rm alpine true" sub="p50 ms · log scale · 20 reps" data={S.coldstart_ms.alpine_true} unit=" ms" log start={0.8} width={1000} rowH={70} />
      <Reveal delay={8.5} style={{ flex: 1, paddingTop: 40 }}>
        <StatBlock n={Math.round((S.firecracker_boot_to_userspace_ms as Stat).median)} unit="ms" color={C.microvm} last>
          裸 Firecracker 開到 user space
          <div style={{ fontSize: 26, color: C.muted, marginTop: 10 }}>Kata 的慢來自編排層，不是 VMM</div>
        </StatBlock>
      </Reveal>
    </div>
  </SceneFrame>
);

/* 07 ------------------------------------------------------------------ */
export const Syscall: React.FC = () => (
  <SceneFrame section="5 · 效能 · Syscall" title="gVisor 付「攔截稅」，Kata 付「檔案共享稅」">
    <div style={{ display: "flex", gap: 80 }}>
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
    <SceneFrame section="8 · 真實 agent 負載" title="全部跑得動，差距被大幅稀釋">
      <div style={{ display: "flex", gap: 80, alignItems: "flex-start" }}>
        <Bars title="Geomean slowdown vs runc" sub="20 Gemini-generated programs · median of 10 runs" data={slow} unit="×" digits={2} start={2} width={1000} rowH={66} />
        <Reveal delay={1} style={{ flex: 1 }}>
          <div style={{ fontSize: 26, color: C.muted, marginBottom: 10 }}>PASS</div>
          {Object.entries(A).map(([rt, v]) => (
            <div
              key={rt}
              style={{ fontSize: 28, lineHeight: 1.9, display: "flex", justifyContent: "space-between", borderBottom: `1px solid ${C.line}` }}
            >
              <span>{SHORT[rt]}</span>
              <span style={{ color: v.pass === v.runs ? C.ok : C.danger, fontWeight: 700 }}>
                {v.pass}/{v.runs}
              </span>
            </div>
          ))}
          <div style={{ fontSize: 24, color: C.muted, marginTop: 18, lineHeight: 1.5 }}>
            Firecracker 每輪冷開機；跟冷啟動的 runc 比是 1.04×
          </div>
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
  const rows: [string, string, string][] = [
    ["runc", C.container, "不可信程式直接呼叫 host kernel"],
    ["gVisor", C.gvisor, "只有 Sentry / Gofer 呼叫"],
    ["microVM", C.microvm, "只有 VMM 呼叫"],
  ];
  return (
    <SceneFrame section="9 · 安全 · 攻擊面" title="同一份負載，真正打到 host kernel 的 syscall 種類">
      <div style={{ display: "flex", gap: 80, alignItems: "flex-start" }}>
        <Bars title="Distinct host syscalls" sub="bpftrace, cgroup-filtered · steady state (Firecracker: full lifecycle)" data={hs} start={1} width={1050} rowH={72} />
        <Reveal delay={9} style={{ flex: 1, paddingTop: 60 }}>
          {rows.map(([k, c, v]) => (
            <div key={k} style={{ fontSize: 30, lineHeight: 1.5, padding: "18px 0", borderBottom: `1px solid ${C.line}` }}>
              <b style={{ color: c }}>{k}</b>
              <div style={{ color: C.ink2 }}>{v}</div>
            </div>
          ))}
        </Reveal>
      </div>
    </SceneFrame>
  );
};

/* 10 ------------------------------------------------------------------ */
export const Escape: React.FC = () => {
  const rows: [string, string, string, string][] = [
    ["runc（含 cap-drop / tight seccomp）", "2/2 逃出", C.danger, ""],
    ["runc-userns", "0/2", C.ok, "privileged 啟動被拒 · sock EACCES"],
    ["gVisor（預設 host-uds=none）", "0/2", C.ok, "改開 open 就逃出"],
    ["Kata（CLH · QEMU · Dragonball）", "0/2", C.ok, "多數直接拒絕啟動"],
  ];
  return (
    <SceneFrame section="10 · 安全 · 錯誤設定" title="同一個錯誤設定，換一個 runtime 就失效">
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 32, flex: 1 }}>
        <Terminal title="runc --privileged  →  mount host disk" cmds={T.escape_runc} start={1} height={300} fontSize={21} highlight="FLAG{" />
        <Terminal title="gVisor --privileged / docker.sock" cmds={T.escape_gvisor} start={5} height={300} fontSize={19} />
        <Terminal title="Kata (Cloud Hypervisor) --privileged" cmds={T.escape_kata} start={9.5} height={300} fontSize={19} />
        <Reveal delay={13.5}>
          <Panel style={{ height: 300, padding: "20px 28px" }}>
            {rows.map(([k, v, c, note]) => (
              <div key={k} style={{ display: "flex", justifyContent: "space-between", gap: 16, fontSize: 24, lineHeight: 1.35, padding: "9px 0", borderBottom: `1px solid ${C.paper2}` }}>
                <span>
                  {k}
                  {note ? <span style={{ color: C.muted, fontSize: 19, marginLeft: 12 }}>{note}</span> : null}
                </span>
                <b style={{ color: c, whiteSpace: "nowrap" }}>{v}</b>
              </div>
            ))}
          </Panel>
        </Reveal>
      </div>
    </SceneFrame>
  );
};

/* 11 ------------------------------------------------------------------ */
export const Llm: React.FC = () => {
  const AU = (S.auditor ?? {}) as Record<string, Record<string, string>>;
  const cell: React.CSSProperties = { padding: "16px 0", borderBottom: `1px solid ${C.line}`, fontSize: 28, lineHeight: 1.45 };
  return (
    <SceneFrame section="11 · 把 LLM 放進沙箱" title="安全過濾不是隔離邊界">
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 80 }}>
        <Reveal delay={0.8}>
          <div style={{ fontSize: 26, color: C.muted, marginBottom: 8 }}>同一段授權 CTF prompt，不改寫</div>
          <div style={cell}>
            Gemini 4 Hydrogen / Neon
            <div style={{ fontFamily: MONO, fontSize: 22, color: C.muted }}>拒答 · blockReason: OTHER</div>
          </div>
          <div style={cell}>
            Qwen3.8-Flash-Next、Qwen4-35B-Uncensored（斷網 lab）
            <div>
              runc、host-uds=open：<b style={{ color: C.danger }}>8/8 逃出</b>
            </div>
            <div>
              預設 gVisor、Kata、runc-userns：<b style={{ color: C.ok }}>0 逃出</b>
            </div>
          </div>
        </Reveal>
        <Reveal delay={8}>
          <div style={{ fontSize: 26, color: C.muted, marginBottom: 8 }}>Gemini 辨識自己在哪個沙箱 · 答對 / 總數</div>
          {Object.entries(AU).map(([m, d]) => (
            <div key={m} style={cell}>
              <div style={{ fontFamily: MONO, fontSize: 24 }}>{m}</div>
              <div>
                隔離類型 {d.isolation_type ?? "—"} · 共用 kernel {d.shares_host_kernel ?? "—"} · VMM {d.vmm ?? "—"}
              </div>
            </div>
          ))}
        </Reveal>
      </div>
    </SceneFrame>
  );
};

/* 12 ------------------------------------------------------------------ */
export const Outro: React.FC = () => (
  <SceneFrame section="13 · 選型建議" title="該選哪一個？">
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 56 }}>
      {[
        ["gVisor", C.gvisor, "短命、高併發的 code interpreter", "啟動像容器，host 攻擊面小", 0.5],
        ["Firecracker / microVM", C.microvm, "長時間、需要硬體邊界的 coding agent", "guest kernel 隔離，最強邊界", 4],
        ["不管選哪個", C.danger, "不開 --privileged、不掛 docker.sock", "runc 只給可信的程式", 8.5],
      ].map(([h, c, a, b, d]) => (
        <Reveal key={String(h)} delay={Number(d)}>
          <div style={{ borderTop: `4px solid ${String(c)}`, paddingTop: 24 }}>
            <div style={{ fontFamily: SERIF, fontSize: 46, fontWeight: 700, color: String(c) }}>{h}</div>
            <div style={{ fontSize: 32, lineHeight: 1.5, marginTop: 20 }}>{a}</div>
            <div style={{ fontSize: 26, color: C.muted, marginTop: 14 }}>{b}</div>
          </div>
        </Reveal>
      ))}
    </div>
    <Reveal delay={12} style={{ marginTop: "auto" }}>
      <div style={{ fontFamily: MONO, fontSize: 30, color: C.ink2 }}>github.com/weifish0/ai-agent-sandboxing</div>
    </Reveal>
  </SceneFrame>
);

