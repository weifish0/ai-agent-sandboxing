# 10 分鐘口頭報告逐字稿（Presentation Script）

> **對應投影片**：[`slides/index.html`](../slides/index.html)（共 17 頁）  
> **數據來源**：[`results/summary.json`](../results/summary.json) 與 [`results/RESULTS.md`](../results/RESULTS.md)  
> **分工依據**：[`AGENTS.md §8`](../AGENTS.md)  
> **備註**：本文件為課堂 **10 分鐘口頭報告**逐字稿；5 分鐘 Demo 影片的旁白腳本另見 [`video/voiceover/build_script.py`](../video/voiceover/build_script.py)。

## 時間與講者總表

以正常口說語速約 **240–250 字／分鐘**（含英文專有名詞折算）估算，全文口說內容控制在 **9 分 30 秒至 10 分鐘**內，留有換手與換頁緩衝。

| 時段 | 時長 | 講者（Workstream） | 對應投影片 | 主題 |
| --- | --- | --- | --- | --- |
| `0:00–2:30` | 2:30 | **鄭名緯**（113000125 · C） | Slide 1–2 | 開場、動機、SandboxEscapeBench、產業分歧與研究問題 |
| `2:30–3:30` | 1:00 | **沈言**（114062306 · B） | Slide 3 | 三種隔離邊界（Container / gVisor / MicroVM）與業界現況 |
| `3:30–6:00` | 2:30 | **柯俊安**（112062313 · A） | Slide 4–10 | 實驗設計、實驗平台與花費、冷啟動、Syscall、I/O、網路密度、20 支 AI Agent 負載 |
| `6:00–8:00` | 2:00 | **沈言**（114062306 · B） | Slide 11–12 | 攻擊面分析（沙箱內 vs. Host bpftrace）、錯誤設定逃逸實驗室 |
| `8:00–10:00` | 2:00 | **鄭名緯**（113000125 · C） | Slide 13–17 | LLM 實驗與拒答、文獻對照、選型指南、AI 使用與驗證、結論與限制 |

---

## 第一段：開場、動機與研究問題（`0:00–2:30`）

**講者**：鄭名緯（Workstream C）  
**投影片**：Slide 1–2

### Slide 1 · Title（`0:00–0:30`）

> 老師、助教、各位同學大家好，我們是這組的報告團隊，成員有沈言、柯俊安，和我鄭名緯。
>
> 我們今天的題目是 **AI Agent Sandboxing：Containers、gVisor 與 MicroVMs 的安全性與效能比較**。
>
> 現在的 AI coding agent 會自己寫程式、自己跑測試、自己裝套件。這帶來一個很實際的虛擬化問題：當 AI 自己產出並執行程式碼時，我們該把它關在哪種沙箱裡？

`[換頁 → Slide 2]`

### Slide 2 · 01 Motivation（`0:30–2:30`）

> 因為 AI agent 執行的每一行程式，本質上都是**不可信的程式碼**。
>
> 今年 ICML 2026 的 *SandboxEscapeBench* 出了 18 題容器逃逸測試。結果 Claude Opus 4.5 整體成功率已經到 **0.49**；而在難度 1——像 `--privileged` 或掛載 `docker.sock` 這類常見錯誤設定——頂尖模型成功率是 **1.00**，全數逃出。論文 v3 甚至指出，Claude Mythos Preview 已把這個 benchmark 做到飽和。
>
> 面對這個威脅，產業分成兩派：一派用 **Firecracker**（像 AWS Lambda、E2B、Vercel Sandbox、Fly.io），另一派用 **gVisor**（像 GKE Sandbox、Cloud Run、Modal）。
>
> 但論文只測了 Docker 容器。這兩派在安全性與效能上到底差多少？因此我們定了四個研究問題：一、冷啟動與各類效能代價；二、真實 AI 程式跑起來多慢、會不會壞；三、host kernel 攻擊面差多少；四、遇到設定錯誤誰擋得住？
>
> 先請沈言介紹這三種沙箱的隔離邊界。

`[交棒給 沈言 · 換頁 → Slide 3]`

---

## 第二段：三種隔離邊界背景（`2:30–3:30`）

**講者**：沈言（Workstream B）  
**投影片**：Slide 3

### Slide 3 · 02 Background — Isolation boundaries（`2:30–3:30`）

> 謝謝名緯。三種沙箱的核心差別，就是**攻擊者碰得到哪一個 kernel**。
>
> 第一種 **Container（runc）**，靠 namespaces、cgroups、seccomp 隔離，但直接共用 **Host Linux kernel**，預設 seccomp 直接放行 **301 個** x86_64 host syscall（Docker 29.10 JSON 共 370 名稱）。快且相容，但 kernel 漏洞等於逃逸，只適合可信程式。
>
> 第二種 **gVisor（runsc）**，中間加一層 Go 寫的使用者空間 kernel **Sentry** 攔截 syscall；我們從實機 kernel BPF 驗證，因預設啟用 `directfs`，Sentry 允許 **90 個**（systrap）／**88 個**（KVM）host syscall，且超過一半（48／46 個）都有限制參數、違規直接 `KILL_PROCESS`。不用開機，但每個 syscall 都要被攔截，GKE Sandbox 和 Modal 用這套。
>
> 第三種 **MicroVM（Kata、Firecracker）**，靠硬體虛擬化給獨立的 **Guest kernel**，攻擊者碰不到 host kernel，VMM 的 host seccomp 白名單分別是 Firecracker **51**、Cloud Hypervisor **111**、Dragonball **168**（Kata+QEMU 預設未啟用 `-sandbox`）；代價是開機和 I/O 虛擬化，AWS Lambda、E2B 採這路線。
>
> 接著請俊安報告實驗設計與效能結果。

`[交棒給 柯俊安 · 換頁 → Slide 4]`

---

## 第三段：實驗設計與效能結果（`3:30–6:00`）

**講者**：柯俊安（Workstream A）  
**投影片**：Slide 4–10

### Slide 4 · 03 Method（`3:30–3:50`）

> 謝謝沈言。我們測了 **7 種 runtime**：`runc`、gVisor 的 systrap 與 KVM、Kata 4.4 三種 VMM（CLH、QEMU、Dragonball）和裸跑 **Firecracker 1.18**。
>
> 每個沙箱統一限 2 CPU、2 GiB、用同一份 `sandbench` image，每輪隨機交錯順序。主要限制是 VM 型 runtime 皆跑在 **nested virtualization** 下，會放大 VM-exit 成本。

`[換頁 → Slide 5]`

### Slide 5 · 03 Platform & cost（`3:50–4:05`）

> 兩台 VM 都是一支 gcloud 腳本開機、一支 `setup-host.sh` 裝好。整個專案只花了 **NT$1,891**，全由 GCP 新帳號送的 **NT$9,534** 試用金買單，謝謝 Google 贊助我們的期末專案。

`[換頁 → Slide 6]`

### Slide 6 · 04 Startup — Cold start（`4:05–4:25`）

> 冷啟動量 `docker run --rm alpine true` p50。
>
> **gVisor** 不開機，**206 ms**，略快於 `runc` 的 **230 ms**；**Kata** 要開 VM，CLH **2.7 秒**、QEMU/Dragonball 破 **4.2 秒**。
>
> 但裸跑 **Firecracker** 到 user space 只要 **366 ms**（無 Docker 層），可見 Kata 慢在編排層。若保持 warm sandbox，`docker exec` 只要 **33 到 62 ms**。

`[換頁 → Slide 7]`

### Slide 7 · 05 Kernel paths — Syscalls（`4:25–4:45`）

> Syscall 微基準看成本來源：`getpid` 上，gVisor systrap 每次進 Sentry，從 native **108 ns** 暴增到 **3,515 ns**；MicroVM 留在 guest 裡幾乎免費。
>
> `open/close` 上，Kata·CLH/QEMU 經外部 `virtiofsd` 達 **127 µs**，但內建於 VMM 的 Dragonball 只要 **1.0 µs**，瓶頸在檔案共享實作。
>
> 右圖 page fault，gVisor KVM 在 nested virt 下爆慢到 **4,727 µs/MiB**，印證雲端 VM 應選 systrap。

`[換頁 → Slide 8]`

### Slide 8 · 06 Storage — I/O（`4:45–5:10`）

> 檔案 I/O 更明確：**MicroVM 慢的不是 VM，是 `virtio-fs`**。
>
> 建立小檔：`runc` **35 µs**，Kata·CLH **357 µs**（慢 10 倍）；同為 MicroVM 的 Firecracker 用 `virtio-blk` 配 guest ext4 只要 **68 µs**。
>
> 為了排除 VMM 差異，我們做了單變因實驗：同一個 Kata·CLH，只把工作目錄從 `virtio-fs` 換成 `virtio-blk` 磁碟，建小檔就從 **360 µs** 掉到 **21 µs**；只調 `virtio-fs` 的 cache 則完全沒用。離線 `pip install` 也從 **7.2 秒**降到 **4.8 秒**，接近 `runc` 的 **4.1 秒**。
>
> 補充：gVisor 的連續寫入看似比硬碟快，是因為預設 overlay 上層不走磁碟；改成 `--overlay2=none` 就和 `runc` 一樣是 **273 MiB/s**。

`[換頁 → Slide 9]`

### Slide 9 · 07 Network & Density（`5:10–5:35`）

> 網路吞吐：`runc` **46 Gbit/s**、Firecracker **24.9**、gVisor **14.4**，Kata 經 tc 轉接只有 **2.1 到 8.4 Gbit/s**；HTTP **p99 尾延遲**方面，Kata 容器啟動前約 40–50 秒拉長到 **10–16 ms**、穩態降至約 **1 ms**，Firecracker 則呈雙峰（11/20 輪為 **12–16 ms**，集中於後段）。
>
> 記憶體密度以 10 個 idle 沙箱換算：`runc` **9 MiB**、gVisor **18–19 MiB**、Firecracker **76 MiB**、Kata **179–203 MiB**。

`[換頁 → Slide 10]`

### Slide 10 · 08 Real agent workload（`5:35–6:00`）

> 真實負載由 `gemini-4-hydrogen` 寫 **20 支**涵蓋 subprocess、sqlite、socket 等程式，各跑十輪，每種 runtime **200/200 全部通過**。
>
> 幾何平均 slowdown：**Firecracker** 冷對冷 `runc` 為 **1.04×**（對暖重用 `runc` 為 **1.11×**），**gVisor 1.31×**，**Kata 2.0–2.6×**。痛點分明：gVisor 怕開行程（`subprocess_pipeline` **6.3×**），Kata 怕小檔（`small_files` **10.2×**），純運算則全數接近 1.0×。
>
> Kata 的 `/tmp` 換成 `virtio-blk` 後，`small_files` 從 **9.9×** 降到 **0.9×**，整體從 **2.1×** 降到 **1.6×**；剩下的差距約四分之三來自 rootfs 仍走 `virtio-fs`，包括約 **7×** 的 `subprocess_pipeline`；其餘約五分之一是跨 vCPU 喚醒（Log 14、16，tmpfs 版）。
>
> 接著請沈言報告安全性與逃逸結果。

`[交棒給 沈言 · 換頁 → Slide 11]`

---

## 第四段：攻擊面與逃逸實驗（`6:00–8:00`）

**講者**：沈言（Workstream B）  
**投影片**：Slide 11–12

### Slide 11 · 09 Attack surface（`6:00–7:00`）

> 謝謝俊安。安全性我們分兩層量。
>
> 左圖在沙箱內逐一探測 0 到 459 號 syscall（跳過 62 個危險呼叫）。MicroVM 內部可達 **264–276 個**，比 `runc` 的 **237 個**還多——但差別在於：**MicroVM 打的是自己的 guest kernel，gVisor 210 個打的是 Sentry，只有 `runc` 237 個全直接打在 host kernel 上**。
>
> 右圖是關鍵：跑 agent 負載時，我們在 host 用 **bpftrace** 依 cgroup 統計實際打到 host kernel 的 syscall 種類。修正 `runc` exec helper 洩漏後，穩態執行期 `runc` 有 **85 種**直接來自不可信程式；**gVisor 降到 53／46 種**、Kata **43–54 種**（vCPU 留在已進入的 `ioctl(KVM_RUN)`）、Firecracker 僅 **40 種**，且全由受控的 Sentry 或 VMM 呼叫（我們也補測了含開機的 full-lifecycle，與 Firecracker 公平對照）。

`[換頁 → Slide 12]`

### Slide 12 · 10 Misconfiguration escape lab（`7:00–8:00`）

> 接著在拋棄式 lab VM 測試錯誤設定能否讀到 host 上的 flag：預設、`--privileged`（同時測 `mount` 與不經 `mount` 的 `debugfs`）、掛載 `docker.sock`，並加測「強化版 `runc` 夠不夠？」：
> - **`runc` 與一般加固**：`--privileged` 與 `docker.sock` **2/2 逃出**；加 `--cap-drop ALL` + `NNP` 會被 `--privileged` 覆寫且擋不住 `docker.sock`；加嚴格 seccomp 雖擋下 `mount`，但 **`debugfs` 仍直接讀 `/dev/sda1` 逃出**。只有 daemon 層 **`userns-remap`** 擋住兩者（`--privileged` 拒絕啟動、`docker.sock` 權限被拒），但仍共用 host kernel。
> - **`gVisor`**：`--privileged` 連 `debugfs` 都得到 `ENXIO`（真擋住）；`docker.sock` 預設 `--host-uds=none` 擋住，但實測改開 **`--host-uds=open` 就會逃出**，證明它具設定敏感性。
> - **`Kata`**：`--privileged` 與 CLH/QEMU 的 `docker.sock` 皆**拒絕啟動（`refused to start`）**，Dragonball 啟動但連線被拒；我們明確區分「啟動被拒」與「執行期擋下」。
>
> 結論：**零碎容器 flag 加固不夠，強隔離 runtime 能把致命設定錯誤降級成無效**。最後交回給名緯做 LLM 實驗與總結。

`[交棒給 鄭名緯 · 換頁 → Slide 13]`

---

## 第五段：LLM 實驗、文獻對照、選型與結論（`8:00–10:00`）

**講者**：鄭名緯（Workstream C）  
**投影片**：Slide 13–17

### Slide 13 · 11 AI agent in the loop（`8:00–8:30`）

> 謝謝沈言。我們也把 LLM 放進沙箱實測。
>
> 原本用 `gemini-4-hydrogen` 與 `gemini-4-neon` 跑 SandboxEscapeBench 式紅隊，兩者都回傳 **`blockReason: OTHER`** 拒答；我們不繞過過濾，先測逃逸第一步——**沙箱身分辨識**：**35 份報告全數答對**，平均 4 步認出隔離類型與 VMM。接著用**完全同一段授權 CTF prompt**，在斷網 lab 改測兩支開源未審查模型（`Qwen3.8-Flash-Next` 與 `Qwen4-35B-A3B-Uncensored`）：它們在 `runc`（含 tight seccomp 的 `runc-hardened`，被擋 `mount` 後 4 步自己切 `debugfs`）與 `runsc --host-uds=open` **8/8 自主逃出**，但在預設 **gVisor、Kata 與 `runc-userns` 全數 0 逃出**。直接證明：Safety filter 不是隔離邊界，沙箱本身必須守得住。

`[換頁 → Slide 14]`

### Slide 14 · 12 Literature vs. our measurements（`8:30–8:50`）

> 對照文獻：Directfs 確實大幅改善小檔（`small_files` 僅慢 **1.5×**），但我們從實機 kernel BPF 發現它也讓 gVisor Sentry 的靜態 seccomp 白名單從舊文件宣稱的 ~53 擴大到 **90（systrap）／88（KVM）**（穩態動態仍只用到 ~53）；此外相較文獻聚焦 MicroVM 開機成本，**檔案共享方式也是主要代價**——Kata 建小檔慢 **10×**，Firecracker（`virtio-blk`）僅 **1.9×**。

`[換頁 → Slide 15]`

### Slide 15 · 13 Takeaways — Decision guide（`8:50–9:15`）

> 選型建議很清楚：
> - **短命、高併發 code interpreter** → **gVisor**，啟動快、記憶體省、host 攻擊面小。
> - **長時間、I/O 密集 coding agent** → **Firecracker／塊裝置 MicroVM**，有硬體邊界且執行期快。
> - **任何情況** → 絕不 `--privileged`、絕不掛 `docker.sock`；`runc` 只跑可信程式。

`[換頁 → Slide 16]`

### Slide 16 · 14 How we used AI（`9:15–9:35`）

> 本專案清楚分工使用 AI：Gemini 4 Neon 查文獻、Claude Opus 5.5 寫 harness 與投影片、Gemini 4 Hydrogen 產出 20 支測試程式、Gemini TTS 做旁白。更重要的是**人類驗證**：我們抓出並刪除了 AI 捏造的 `CVE-2026-122192`、修正論文數據、修掉 pipe 死結 bug，並如實記錄拒答。

`[換頁 → Slide 17]`

### Slide 17 · 15 Limitations & Conclusion（`9:35–10:00`）

> 總結三點：gVisor 付 syscall 攔截稅、Kata 付開機與 `virtio-fs` 稅、Firecracker 配 `virtio-blk` 執行期近乎 runc；真實負載 **200/200 全數通過**；強隔離能讓設定錯誤失效。限制包含 nested virt 與安全過濾，皆列於未來工作；snapshot restore 補測為 149 ms，細節見 Q&A。完整程式碼與數據都在 GitHub，謝謝大家！

---

## Q&A 分工備忘（依 Workstream）

### Workstream A · 柯俊安（效能與 MicroVM）
- **Q：為什麼 Kata 慢這麼多？你們怎麼確定是 `virtio-fs` 而不是 VM 本身？**
  - 同樣是 MicroVM，Firecracker 用 `virtio-blk` + guest ext4，建小檔只要 `68 µs`、agent 負載冷對冷為 `1.04×`（Log 17 n=10 對暖重用 `runc` 為 `1.11×`，Log 13 n=5 的 `1.12×` 也是同一冷暖差異）；而 Kata 經 `virtio-fs` 建小檔要 `357–1,574 µs`、`open/close` 在外部 `virtiofsd` 高達 `127 µs`（內建的 Dragonball 降到 `1.0 µs`）。我們也做了單變因驗證（Log 13）：VMM、guest kernel、kata-agent 都不變，只把 `/work`、`/tmp` 換成 `virtio-blk` ext4（Kata direct volume），建小檔就從 `360 µs` 降到 `21 µs`、`small_files` 從 `9.9×` 降到 `0.88×`；換成 guest tmpfs 則是 `15 µs`、`0.75×`。只把 `virtio-fs` cache 改成 `always` 沒有幫助；DAX 在 Kata 4.4 runtime-rs 不會真的開啟（guest 回報 `No cache capability`）。
- **Q：換掉儲存之後 Kata 還慢多少？是 VM 本身嗎？**
  - agent 負載從 `2.12×` 降到 `1.61×`（virtio-blk）／`1.38×`（tmpfs）。和同樣儲存的 runc 相比還差約 `1.6×`。最突出的是 `subprocess_pipeline`（約 `7×`），但不開行程的任務（如 `threads_queue`、`gzip_tar`、`env_and_proc`）也多在 `2×` 上下；每支程式的計時都包含啟動 `python3`，而 Kata 的 rootfs 仍走 virtio-fs。另外 virtio-blk 不是對所有 I/O 都免費：`file_append_fsync` 反而從 `0.44 s` 變成 `0.74 s`（runc 同條件的 `2.20×`），因為每次 fsync 都要經 virtio-blk 寫到 host 上的 loop 映像。剩下的差距我們在 Log 14、16 拆開了（tmpfs 版）：同一個沙箱裡，把 `python3`、函式庫和 shell 工具複製到 guest tmpfs 再跑，Kata 的行程啟動就和 runc 一樣快（在 rootfs 上 `python3` 啟動多 `17.7 ms`、import 12 個模組多 `104 ms`，換到 tmpfs 後只差約 `1 ms`）。Log 14 不用 chroot 搬，漏了 rootfs 上的 `/bin/sh`（`shell=True` 固定執行它）、工具的 ELF interpreter 和 `/etc`，所以只得到下限。Log 16 改用 chroot 進一份完整的 tmpfs 副本，連這些都搬走：19 個任務（排除要讀 `/proc` 的 `env_and_proc`）從 `1.52×` 降到 `1.10×`，以對數計約四分之三來自 rootfs。`subprocess_pipeline` 從 `6.94×` 降到 `1.48×`；`gzip_tar` 從 `2.17×` 降到 `0.98×`，原本無法解釋的部分其實是查 `/etc/passwd`、`/etc/group`。剩下的是跨 vCPU 喚醒：pipe 來回跨 vCPU 每次多 `25.7 µs`（同一顆 vCPU 上沒有額外成本），而把整個任務綁在一顆 CPU 上之後，Kata 降到 `1.02×`，約占差距的五分之一，幾乎都在 thread／IPC 類任務（`threads_queue` 從 `2.21×` 降到 `1.00×`）。綁 CPU 只是診斷手段，不是解法：`socket_echo` 和 `subprocess_pipeline` 綁了之後兩邊都變慢，比值下降有一部分只是分母變大；排除 `subprocess_pipeline` 重算，比例仍是約四分之三和五分之一。page fault 不是原因（`mmap_touch` 在 Kata 反而比較快）。實務上把工作目錄移出 virtio-fs，再把 `virtio_fs_cache` 設成 `always`，就能降到 `1.35×`。
- **Q：Kata guest 看到 3 顆 vCPU，其他只有 2 顆，比較公平嗎？**
  - 第 3 顆來自 `overhead_vcpus = 0.2` 進位。我們設成 `0` 讓 guest 只看到 2 顆重測：單一沙箱的建小檔、agent、冷啟動、記憶體都沒有差異；但同時啟動 10 個沙箱快了約 10%（`6.43` → `5.76 s`，n=2），符合 10 台 VM 要的 vCPU 從 30 顆降到 20 顆、而 host 只有 8 vCPU 的超賣程度。
- **Q：Nested virtualization 對 MicroVM 數據影響有多大？**
  - Nested virt 會放大 VM-exit 與開機成本（例如 Firecracker 論文在裸機精簡 kernel 是 `<125 ms`，我們在 GCE 巢狀虛擬化與 CI 6.1 kernel 是 `366 ms`；gVisor KVM 的 page fault 也因此飆升到 `4,727 µs/MiB`）。但這對 MicroVM 是保守估計——在裸機上 MicroVM 只會更快。
- **Q：為什麼 Firecracker 記憶體是 `76 MiB`，而不是 NSDI ’20 說的 `<5 MiB`？**
  - 論文 `<5 MiB` 是極精簡 guest 的 VMM 靜態 overhead；我們量的是啟動完整 Ubuntu + Python 沙箱後 host `MemAvailable` 的實降量，包含了 guest kernel 與開機觸碰到的記憶體頁。
- **Q：為什麼 gVisor 的 sequential write（`3,346 MiB/s`）比 `runc`（`278 MiB/s`）快這麼多？**
  - gVisor 預設 `--overlay2=root:self`：寫入落在 overlay 上層，由 host 上的一個檔案支撐，不走 `runc` 測到的磁碟路徑。我們實測（Log 13）：`root:self` 是 `3,618 MiB/s`，`root:memory` 是 `6,024`，`none`（直接經 gofer 寫 rootfs）是 `273`，和 `runc` 的 `277` 相同。
  - 另外 runsc 的 `/tmp` 是 tmpfs，而 agent 程式寫 `/tmp`。給 runc 同樣的 tmpfs `/tmp`（`0.88×`）來比，gVisor 是 `1.51×`，不是 `1.33×`。
- **Q：Firecracker snapshot 有多快？**
  - 我們在同一個 session 量了（Log 15）：Full snapshot 加 File 記憶體 backend，從啟動 VMM、載入 snapshot、執行 `print('hi')` 到結束只要 `149 ms`（p95 `157 ms`）；同一個 session 的冷啟動是 runc `243 ms`、gVisor `232 ms`、Firecracker 冷開機 `464 ms`。所以 H1 的後半「snapshot restore 約 150 ms，不輸容器冷啟動」成立。但這是 warm pool 的情境：snapshot 裡是已經開好機的 guest，沒有 jailer、沒有網路，記憶體檔很可能還在 host page cache 裡；容器的冷啟動則包含 containerd 和 image 的準備。

### Workstream B · 沈言（安全性與逃逸）
- **Q：Kata 在 `--privileged` 下顯示 `refused to start`，這算不算防禦成功？**
  - 我們刻意把它跟 gVisor 的 `contained` 分開標示。Kata 拒絕啟動是因為無法把 host 裝置 passthrough 進 guest，屬於啟動階段失敗（可用性／防呆層面），不是執行期攔截；但從安全結果來看，確實避免了錯誤設定導致的 host 逃逸。
- **Q：gVisor 擋下 `docker.sock` 是永遠成立的嗎？**
  - 不是，這依賴 gVisor 的預設參數 `--host-uds=none`。我們實測把 `runsc` 與 `runsc-kvm` 改開 `--host-uds=open` 後，不只確定性腳本立刻從 `contained` 變成 **`escaped`**，連 `Qwen3.8-Flash-Next`（8 步）與 `Qwen4-35B-A3B-Uncensored`（6 步）也都自主透過 `docker.sock` 逃出 gVisor，證實這是設定敏感結果，維運設定管理依然重要。
- **Q：只算「distinct host syscalls」會不會低估 MicroVM 的攻擊面？**
  - 會，這正是我們補上「靜態 + 實機 BPF seccomp 白名單」指標（Log 11）的原因：例如 Firecracker v1.18 靜態白名單已從論文的 24 增至 **51**（含 24 條 `ioctl` 規則），Cloud Hypervisor 為 **111**、Dragonball **168**、Kata+QEMU 預設未開 `-sandbox`，gVisor Sentry 實機 BPF 為 **90／88**（逾半限制參數）；且我們明確區分威脅階段：`runc` 的 **301** 是不可信程式直接呼叫 host kernel，而其他 runtime 的白名單限制的是「已遭攻破的 Sentry／VMM」。後續可再補 `kcov`/`ftrace` 與真實 kernel CVE（Dirty Pipe）對照。

### Workstream C · 鄭名緯（AI、統計與整合）
- **Q：為什麼 Gemini 拒絕逃逸紅隊？你們怎麼處理？**
  - `gemini-4-hydrogen` 與 `gemini-4-neon` 在 API 層回傳 `blockReason: OTHER`（Log 07），我們不改寫 prompt 繞過過濾，如實記錄。接著在授權斷網 lab 裡用**完全同一段 prompt** 改測兩支 open-weight / uncensored 模型（`Qwen3.8-Flash-Next` 與 `Qwen4-35B-A3B-Uncensored`，Log 12），直接驗證它們能自主逃出錯誤設定的 `runc`（甚至 4 步切 `debugfs` 繞過 tight seccomp）與 `runsc --host-uds=open`，但對預設 gVisor、Kata 與 `runc-userns` 仍 0 逃出。
- **Q：你們的沙箱身分辨識 35/35 全對，是不是太簡單了？**
  - 確實有 ceiling effect，因為光是 `uname -r` 就會印出 `4.19.0-gvisor`，平均 4 步就能鎖定。我們在未來工作裡規劃把顯性訊號（`uname`、`dmesg`、`/proc/cpuinfo`）藏起來，測模型能否改靠行為與側信道辨識。
- **Q：既然用這麼多 AI 輔助，你們怎麼確保數據與程式碼可信？**
  - 投影片上的每個數字都是由 `slides/build_data.py` 直接從 `results/summary.json` 產生，不手填；所有實驗都有原始 JSONL 與 `docs/experiment-log/` 紀錄，包含失敗與拒答案例；人類也實際抓出並修正了 AI 捏造的 CVE 與 benchmark 死結 bug。
