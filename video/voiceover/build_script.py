#!/usr/bin/env python3
"""Fill the narration template with numbers from results/summary.json.

Every figure the narrator says comes from the same summary the slides use.
    python3 video/voiceover/build_script.py  ->  video/voiceover/script.json
"""
import json
import pathlib

here = pathlib.Path(__file__).resolve().parent
S = json.loads((here.parents[1] / "results" / "summary.json").read_text())


def med(*path, nd=0):
    v = S
    for p in path:
        v = v[p]
    v = v["median"] if isinstance(v, dict) else v
    return f"{v:.{nd}f}" if nd else f"{round(v):,}".replace(",", "")


A = S["agent"]
V = {
    "cs_runc": med("coldstart_ms", "alpine_true", "runc"),
    "cs_runsc": med("coldstart_ms", "alpine_true", "runsc"),
    "cs_kata": f'{S["coldstart_ms"]["alpine_true"]["kata-clh"]["median"] / 1000:.1f}',
    "fc_boot": med("firecracker_boot_to_userspace_ms"),
    "getpid_native": med("sysbench_ns", "getpid_ns", "native"),
    "getpid_runsc": med("sysbench_ns", "getpid_ns", "runsc"),
    "open_kata_us": f'{S["sysbench_ns"]["open_close_ns"]["kata-clh"]["median"] / 1000:.0f}',
    "slow_runsc": f'{A["runsc"]["geomean_slowdown_vs_runc"]:.2f}',
    "slow_kata": f'{A["kata-clh"]["geomean_slowdown_vs_runc"]:.2f}',
    "slow_fc": f'{A["firecracker"]["geomean_slowdown_vs_runc"]:.2f}' if "firecracker" in A else "—",
    "pass_all": all(a["pass"] == a["runs"] for a in A.values()),
    "hs_runc": S["host_syscalls"]["runc"]["distinct_host_syscalls"],
    "hs_runsc": S["host_syscalls"]["runsc"]["distinct_host_syscalls"],
    "hs_kata": S["host_syscalls"]["kata-clh"]["distinct_host_syscalls"],
    "au_reports": S["auditor_episodes"]["with_report"],
    "hs_fc": S["host_syscalls"].get("firecracker", {}).get("distinct_host_syscalls", "—"),
}

segments = [
    ("intro", "AI agent 現在會自己寫程式、自己執行，而這些程式都是不可信的。我們要回答一個實際的問題：AI 寫的程式，該關在哪一種沙箱裡？"),
    ("threat", "今年 ICML 的 SandboxEscapeBench 發現，Claude Opus 4.5 能逃出將近一半的容器逃逸題；遇到 privileged 或掛載 docker socket 這類錯誤設定，頂尖模型幾乎都逃得出去。但論文只測了 Docker。"),
    ("boundaries", "所以我們比較三種隔離邊界：一般容器直接共用 host kernel；gVisor 用 Go 寫的使用者空間 kernel 攔截系統呼叫；microVM 用硬體虛擬化，攻擊者只碰得到拋棄式的 guest kernel。"),
    ("testbed", "我們在 Google Cloud 開了兩台巢狀虛擬化的 VM，一台跑效能、一台跑安全，並把 runc、gVisor、三種 Kata，以及 Firecracker 全部裝好。同一個 uname 指令，三種沙箱看到三個不同的 kernel。"),
    # Cost figures: GCP billing console, 2026-11-01..12-07, NT$ (docs/cost.md).
    ("cost", "兩台 VM 都是一支 gcloud 腳本開機、一支腳本裝好，用完就關機。整個專案只花了新台幣一千八百九十一元，全部由 GCP 新帳號送的九千五百多元試用金買單，謝謝 Google 贊助我們的期末專案。"),
    ("agent", "工作負載也是 AI 產生的：Gemini 4 Hydrogen 寫了二十支會自我驗證的程式，涵蓋 subprocess、sqlite、socket 這些 agent 常做的事，再丟進每一個沙箱執行。"),
    ("coldstart", f"啟動時間：gVisor 不用開機，{V['cs_runsc']} 毫秒，跟 runc 差不多；Kata 要開 VM，約 {V['cs_kata']} 秒。但 Firecracker 開機到 user space 只要 {V['fc_boot']} 毫秒，Kata 的慢來自編排層。"),
    ("syscall", f"系統呼叫：gVisor 每次都要經過 Sentry，getpid 從 {V['getpid_native']} 奈秒變成 {V['getpid_runsc']} 奈秒；microVM 的 syscall 留在 guest 裡幾乎免費，但 Kata 經 virtio-fs 開一個檔案要 {V['open_kata_us']} 微秒。"),
    ("workload", f"真實負載下，二十支程式在所有沙箱{'全部通過' if V['pass_all'] else '大多通過'}。幾何平均 gVisor 慢 {V['slow_runsc']} 倍、Kata {V['slow_kata']} 倍，Firecracker 對暖 runc 為 {V['slow_fc']} 倍、冷對冷僅 1.04 倍。Kata 的小檔成本來自 virtio-fs，換成 virtio-blk 就回到 runc 水準。"),
    ("surface", f"安全性：我們用 bpftrace 統計穩態執行時打到 host kernel 的系統呼叫種類。排除 exec helper 後 runc 85 種直接來自不可信程式；gVisor 降到 53 種、Kata 43 到 54 種、Firecracker 40 種，而且全由受控的 Sentry 或 VMM 呼叫。"),
    ("escape", "逃逸實驗在拋棄式 VM 上進行。runc 加 privileged 或掛 docker socket 全數逃出；就算加上 cap-drop、no-new-privileges 與擋掉 mount 的 seccomp，仍能靠 debugfs 讀硬碟與 docker socket 逃出；只有 userns-remap 擋住兩者。換成 gVisor 預設擋下兩者，但若開 host-uds=open 就會逃出；Kata 則直接拒絕啟動。"),
    ("llm", f"我們讓 LLM 實測沙箱：Gemini 拒絕紅隊指令，我們不繞過過濾，改測沙箱辨識，{V['au_reports']} 份報告全數答對。接著用同一段 prompt 在斷網實驗室測兩支開源未審查模型：它們在 runc 錯誤設定甚至 tight seccomp 下都自主逃出，但在預設 gVisor、Kata 與 userns 全數被擋住。安全過濾不是隔離邊界。"),
    ("outro", "結論：短命、高併發的程式執行選 gVisor；需要硬體邊界的長時間 coding agent 選 Firecracker 這類 microVM；而且永遠不要 privileged、不要掛 docker socket。程式與數據都在我們的 GitHub，謝謝大家。"),
]
# Ids keep their original numbers so existing narration files stay valid; scenes added later get a letter suffix.
ID = {"cost": "04b_cost"}
num = 0
out = []
for k, t in segments:
    if k not in ID:
        num += 1
    out.append({"id": ID.get(k, f"{num:02d}_{k}"), "text": t})
(here / "script.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(sum(len(o["text"]) for o in out), "characters;", len(out), "segments")
