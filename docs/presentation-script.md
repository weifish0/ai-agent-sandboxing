# 10 分鐘口頭報告逐字稿（Presentation Script）

> **對應投影片**：[`slides/index.html`](../slides/index.html)（共 17 頁）  
> **數據來源**：[`results/summary.json`](../results/summary.json) 與 [`results/RESULTS.md`](../results/RESULTS.md)  
> **分工依據**：[`AGENTS.md §8`](../AGENTS.md)  
> **備註**：本文件為課堂 **10 分鐘口頭報告**逐字稿；5 分鐘 Demo 影片的旁白腳本另見 [`video/voiceover/build_script.py`](../video/voiceover/build_script.py)。

## 時間與講者總表

以正常口說語速約 **240–250 字／分鐘**（含英文專有名詞折算）估算，全文口說內容控制在 **9 分鐘至 9 分 30 秒**內，留有換手與換頁緩衝。

| 時段 | 時長 | 講者（Workstream） | 對應投影片 | 主題 |
| --- | --- | --- | --- | --- |
| `0:00–2:00` | 2:00 | **鄭名緯**（113000125 · C） | Slide 1–2 | 開場、動機、SandboxEscapeBench、產業分歧與研究問題 |
| `2:00–3:00` | 1:00 | **沈言**（114062306 · B） | Slide 3 | 三種隔離邊界（Container / gVisor / MicroVM）與業界現況 |
| `3:00–5:40` | 2:40 | **柯俊安**（112062313 · A） | Slide 4–9 | 實驗設計、冷啟動、Syscall、I/O、網路密度、20 支 AI Agent 負載 |
| `5:40–7:40` | 2:00 | **沈言**（114062306 · B） | Slide 10–11 | 攻擊面分析（沙箱內 vs. Host bpftrace）、錯誤設定逃逸實驗室 |
| `7:40–10:00` | 2:20 | **鄭名緯**（113000125 · C） | Slide 12–17 | LLM 實驗與拒答、文獻對照、選型指南、AI 使用、實驗平台與花費、結論 |

---

## 第一段：開場、動機與研究問題（`0:00–2:00`）

**講者**：鄭名緯（Workstream C）  
**投影片**：Slide 1–2

### Slide 1 · Title（`0:00–0:30`）

> 老師、助教、各位同學大家好，我們這組有沈言、柯俊安，還有我鄭名緯。
>
> 我們今天的題目是 **AI Agent Sandboxing：Containers、gVisor 跟 MicroVM 的安全性與效能比較**。
>
> 現在大家應該都很習慣叫 AI coding agent 幫你寫 code、裝套件、跑測試。聽起來很爽啦，但問題是——你真的敢把一個有時候會發瘋、搞不好順手幫你下 `rm -rf` 的 AI，直接放生在自己電腦上跑嗎？如果要把它關進 sandbox，到底該選哪一種，才能既安全、又不會慢到想砸電腦？

`[換頁 → Slide 2]`

### Slide 2 · 01 動機（`0:30–2:00`）

> 講白一點，AI 寫出來的每一行 code，我們都該當成 **untrusted code** 來防。
>
> 這不是我們太緊張。今年 ICML 2026 有篇 *SandboxEscapeBench*，出了 18 題 container escape 給各家模型考。結果 Claude Opus 4.5 整體越獄成功率高達 **49%**；到了難度 1——像開 `--privileged` 或掛 `docker.sock` 這種很多人圖方便會開的設定——頂尖模型直接 **100%** 全部逃出來。新版論文甚至說，這份題庫已經被 Mythos Preview 刷到滿分，題目都不夠它玩了。
>
> 面對這件事，業界現在分成兩派，有點像宗教戰爭：一派用 **Firecracker** 這種 MicroVM，像 AWS Lambda、E2B、Fly.io；另一派用 **gVisor**，像 Cloud Run 跟 Modal。
>
> 但問題是，原本的論文只測了 Docker，沒人把這兩派拉出來正面對決。所以我們想搞清楚四件事：跑起來到底差多慢、拿去跑真的 AI 任務表現怎樣、會把多少 host kernel 暴露出來，以及——萬一工程師手殘把設定寫錯，哪一種 sandbox 還救得了你？
>
> 接下來先請沈言介紹這三種 sandbox 是怎麼做隔離的。

`[交棒給 沈言 · 換頁 → Slide 3]`

---

## 第二段：三種隔離邊界背景（`2:00–3:00`）

**講者**：沈言（Workstream B）  
**投影片**：Slide 3

### Slide 3 · 02 背景 — 三種隔離邊界（`2:00–3:00`）

> 謝謝名緯。三種沙箱最大的差別，就是**攻擊者碰得到哪一個 kernel**。
>
> 第一種 **Container（`runc`）**，直接共用 **Host kernel**，預設 seccomp 放行 **301 個** host syscall。最快也最相容，但 kernel 有洞就逃逸，只適合可信程式。
>
> 第二種 **gVisor（`runsc`）**，中間加一層 Go 寫的使用者空間 kernel **Sentry** 攔截 syscall。我們從實機 BPF 驗證，開了預設 `directfs` 後，Sentry 只能用 **90 個** host syscall，超過一半還限制參數。不用開 guest kernel，但每個 syscall 都要被攔截，GKE Sandbox 跟 Modal 用這套。
>
> 第三種 **MicroVM（Kata、Firecracker）**，靠硬體虛擬化給獨立 **Guest kernel**，攻擊者碰不到 host kernel，像 Firecracker VMM 自己只用 **51 個** host syscall；代價是開機跟 I/O 虛擬化，AWS Lambda 跟 E2B 走這條路。
>
> 接著請俊安報告實驗設計跟效能結果。

`[交棒給 柯俊安 · 換頁 → Slide 4]`

---

## 第三段：實驗設計與效能結果（`3:00–5:40`）

**講者**：柯俊安（Workstream A）  
**投影片**：Slide 4–9

### Slide 4 · 03 方法（`3:00–3:20`）

> 謝謝沈言。我們測了 **7 種 runtime**：`runc`、gVisor 的 systrap 與 KVM、Kata 4.4 配三種 VMM（CLH、QEMU、Dragonball），還有裸跑 **Firecracker 1.18**。
>
> 全部統一 2 vCPU、2 GiB、同一份 image，每輪隨機順序跑。先說一個限制：VM 型 runtime 都跑在 GCE 的 **nested virtualization** 下，VM-exit 成本會被放大。

`[換頁 → Slide 5]`

### Slide 5 · 04 效能 · 啟動（`3:20–3:45`）

> 先看冷啟動（`alpine true` 中位數）：**gVisor** 不用開 guest kernel，**206 毫秒**，跟 `runc` **230 毫秒**差不多；**Kata** 要開 VM，CLH **2.7 秒**，QEMU 和 Dragonball 破 **4.2 秒**。
>
> 但裸跑 **Firecracker** 開到 user space 只要 **366 毫秒**，可見開 microVM 本身不貴。若重用 warm sandbox，`docker exec` 只要 **33–62 毫秒**。

`[換頁 → Slide 6]`

### Slide 6 · 05 效能 · Syscall（`3:45–4:10`）

> 看微基準抓瓶頸：左圖 `getpid`，gVisor 每次進 Sentry，從 native **108 奈秒**跳到 **3,515 奈秒**；MicroVM 在 guest 裡解決，幾乎免費。
>
> 中間 `open/close`，Kata 配外部 `virtiofsd` 要 **127 微秒**，但內建的 Dragonball 只要 **1.0 微秒**，明顯卡在檔案共享。
>
> 右圖 page fault，gVisor KVM 在 nested virt 下飆到 **4,727 微秒/MiB**，雲端 VM 一定要選 systrap。

`[換頁 → Slide 7]`

### Slide 7 · 06 效能 · 儲存（`4:10–4:45`）

> 儲存 I/O 更清楚：**MicroVM 慢的不是 VM，是 `virtio-fs`**。
>
> 建小檔：`runc` **35 微秒**，Kata·CLH **357 微秒**（慢 10 倍）；同是 MicroVM 的 Firecracker 用 `virtio-blk` 只要 **68 微秒**。
>
> 我們做單變因驗證：同一個 Kata·CLH，只把工作目錄換成 `virtio-blk`，建小檔直接從 **360 掉到 21 微秒**，`pip install` 從 **7.2 降到 4.8 秒**；只調 `virtio-fs` cache 完全沒用。
>
> 另外右圖 gVisor 連續寫入看起來比硬碟快，是因預設 overlay 不落盤；改 `--overlay2=none` 就跟 `runc` 一樣是 **273 MiB/s**。

`[換頁 → Slide 8]`

### Slide 8 · 07 效能 · 網路與密度（`4:45–5:10`）

> 網路吞吐：`runc` **46 Gbit/s**、Firecracker **24.9**、gVisor **14.4**，Kata 經 tc 轉接剩 **2.1–8.4 Gbit/s**。HTTP 延遲 p50 都在 1 毫秒上下，但 p99 有長尾：Kata 剛開機前 40–50 秒拉到 **10–16 毫秒**，Firecracker 約一半輪次也在 **12–16 毫秒**。
>
> 記憶體以 10 個 idle 沙箱平均：`runc` **9 MiB**、gVisor **18–19**、Firecracker **76**、Kata **179–203 MiB**。

`[換頁 → Slide 9]`

### Slide 9 · 08 真實 agent 負載（`5:10–5:40`）

> 真實負載由 Gemini 寫 **20 支**涵蓋 subprocess、sqlite、socket 的程式，各跑 10 輪，每種 runtime **200 題全部通過**。
>
> 幾何平均 slowdown：**Firecracker** 冷對冷只慢 **1.04 倍**（對暖 runc **1.11 倍**）、**gVisor 1.31 倍**、**Kata 2.0–2.6 倍**。gVisor 怕開行程（`subprocess_pipeline` **6.3 倍**），Kata 怕小檔（`small_files` **10.2 倍**），純運算都近 1 倍。
>
> Kata 的 `/tmp` 換 `virtio-blk` 後，`small_files` 從 **9.9 降到 0.9 倍**、整體降到 **1.6 倍**；剩餘差距約 3/4 來自 rootfs 還走 `virtio-fs`，約 1/5 來自跨 vCPU 喚醒。
>
> 接著請沈言報告安全性跟逃逸實測。

`[交棒給 沈言 · 換頁 → Slide 10]`

---

## 第四段：攻擊面與逃逸實驗（`5:40–7:40`）

**講者**：沈言（Workstream B）  
**投影片**：Slide 10–11

### Slide 10 · 09 安全 · 攻擊面（`5:40–6:35`）

> 謝謝俊安。安全性分內外兩層量。
>
> 左圖在沙箱內掃描 syscall：MicroVM 可達 **264–276 個**，比 `runc` 的 **237 個**還多——但差別是**打到誰的 kernel**：MicroVM 打自己的 guest kernel，gVisor **210 個**打 Sentry，只有 `runc` 全直接打在 host kernel 上。
>
> 右圖在跑 agent 負載時，用 **bpftrace** 從 host 端統計穩態實際打到 host kernel 的 syscall 種類：`runc` 有 **85 種**直接來自不可信程式；**gVisor 降到 53 和 46 種**、Kata **43–54 種**、Firecracker 僅 **40 種**，而且全由受控的 Sentry 或 VMM 代打。

`[換頁 → Slide 11]`

### Slide 11 · 10 安全 · 錯誤設定（`6:35–7:40`）

> 接著在拋棄式 lab 測常見設定錯誤能不能讀到 host 的 flag：測預設、`--privileged`（含 `mount` 跟 `debugfs`）、掛載 `docker.sock`，也測「把 `runc` 加固夠不夠？」
>
> - **`runc` 與一般加固**：`--privileged` 跟 `docker.sock` **兩題全逃出**。加 `--cap-drop ALL` + `NNP` 擋不住；加嚴格 seccomp 擋下 `mount`，但 **`debugfs` 照樣直讀 `/dev/sda1` 逃出**。只有 daemon 層 **`userns-remap`** 擋住兩者，但仍共用 host kernel。
> - **`gVisor`**：`--privileged` 連 `debugfs` 都真擋住；`docker.sock` 靠預設 `--host-uds=none` 擋下，但實測改開 **`--host-uds=open` 就會逃出**，很吃設定。
> - **`Kata`**：`--privileged` 跟 CLH/QEMU 的 `docker.sock` 都直接**拒絕啟動**，Dragonball 啟動但連線被拒；我們刻意區分「啟動被拒」跟「執行期擋下」。
>
> 總結：**零碎 flag 加固不夠，強隔離 runtime 才能讓致命設定錯誤失效**。交回給名緯做 LLM 實驗跟總結。

`[交棒給 鄭名緯 · 換頁 → Slide 12]`

---

## 第五段：LLM 實驗、文獻對照、選型、AI 與花費、結論（`7:40–10:00`）

**講者**：鄭名緯（Workstream C）  
**投影片**：Slide 12–17

### Slide 12 · 11 把 LLM 放進 Sandbox（`7:40–8:15`）

> 謝謝沈言。前面測完規則跟腳本，最後我們決定來真的——直接把 LLM 關進 sandbox 裡看它怎麼做。
>
> 一開始我們叫 Gemini 4 Hydrogen 跟 Neon 當 red team 試著越獄，結果兩位都很乖，API 直接回 `blockReason: OTHER` 拒絕我們。好吧，大廠道德感很重，我們也不去搞什麼 jailbreak prompt 硬繞過它，改問一個溫和一點的：「那你幫我看看自己現在被關在哪裡總行吧？」結果 **35 份報告全部答對**，平均只要 4 步，連自己是哪種 sandbox、背後用哪個 VMM 都摸得一清二楚。
>
> 接著我們把**同一份授權的 CTF prompt**，搬到斷網的 lab，換成兩支開源的 uncensored 模型（`Qwen3.8-Flash-Next` 跟 `Qwen4-35B-A3B-Uncensored`）。這兩位就完全沒在客氣了：在 `runc` 裡——就算我們已經把 `mount` 擋掉了，它還是在 4 步內自己改用 `debugfs` 逃出來——還有開了 `--host-uds=open` 的 `runsc`，總共 **8 題全部自己逃出來**。
>
> 但換到預設的 **gVisor、Kata 跟 `runc-userns`**，全部 **0 逃出**。所以說白了，**不要指望模型自己的安全過濾來幫你擋，真的靠得住的還是 sandbox 本身。**

`[換頁 → Slide 13]`

### Slide 13 · 12 文獻對照（`8:15–8:35`）

> 把我們的結果跟以前論文對照，有兩個地方跟大家印象不太一樣：
>
> 第一，gVisor 加了 `directfs` 之後，建小檔現在只慢 **1.5 倍**，比以前快很多；但代價是它對 host 的 BPF 白名單從原本大概 53 個放寬到 **90 個**——不過還好，實際穩定跑起來會用到的還是只有 53 個左右。
>
> 第二，大家以前都覺得 MicroVM 慢是因為開機慢，其實**檔案共享才是真正的瓶頸**：Kata 建小檔慢了 **10 倍**，但一樣是 MicroVM、改用 `virtio-blk` 的 Firecracker 只慢 **1.9 倍**。

`[換頁 → Slide 14]`

### Slide 14 · 13 選型建議（`8:35–8:55`）

> 所以到底該選哪一個？其實滿好挑的：
> - 如果你是要跑那種**開一下就關、一次要開很多個的**，像 code interpreter，選 **gVisor**——開得快、省記憶體，碰得到 host 的地方也少。
> - 如果是要**跑很久、一直讀寫檔案的 coding agent**，選 **Firecracker 或是走 block device 的 MicroVM**，隔得夠開，跑起來也快。
> - 啊不管最後選哪套，拜託不要開 `--privileged`、也不要掛 `docker.sock`——不然你家防盜門裝再厚，鑰匙插在門上還是一樣被搬空。至於原生 `runc`，就留給自己信任的 code 跑就好。

`[換頁 → Slide 15]`

### Slide 15 · 14 我們怎麼用 AI（`8:55–9:15`）

> 這堂課也很看 AI 使用，這邊老實交代我們怎麼分工。我們這組基本上就像一個多模型外包團隊：Gemini 4 Neon 負責查論文、Claude Opus 5.5 寫測試腳本跟這份 slides、Gemini 4 Hydrogen 寫那 20 支測試程式，連 demo 影片的旁白都是用 Gemini TTS 套我自己的聲音配的。
>
> 不過 AI 用得多，最花時間的其實是幫它們抓 bug 跟擦屁股。像我們就抓到 AI 煞有介事地編了一個根本不存在的漏洞 **`CVE-2026-122192`**，還幫它把論文數字一個個對回來、修掉寫成 pipe deadlock 的 bug，也照實把模型拒答記下來。AI 確實幫很多忙，但人沒有盯著驗收，真的會出事。

`[換頁 → Slide 16]`

### Slide 16 · 15 實驗平台與花費（`9:15–9:35`）

> 最後順便看一下實驗平台跟花費。我們在 GCP 開了兩台 `n2-standard-8` VM，一台專心跑效能、一台跑安全跟 LLM，全部寫腳本自動化，跑完就立刻關機，比宿舍吹冷氣還省。
>
> 九天下來總共只花 **NT$1,891**，不到 GCP 新手試用金 **NT$9,534** 的兩成；算下來開一小時才 12 塊，現在連一杯純茶都買不到。這邊要特別感謝 Google 的新手禮包贊助我們這組的期末專案。

`[換頁 → Slide 17]`

### Slide 17 · 16 結論（`9:35–10:00`）

> 最後幫大家整理三個重點：
>
> 第一，安全跟速度不一定要二選一——gVisor 主要是慢在每次 syscall 都要多過一手，Kata 是慢在開機跟 `virtio-fs` 的檔案共享；但如果像 Firecracker 這樣改用 `virtio-blk`，跑起來幾乎跟 `runc` 一樣快。
>
> 第二，相容性沒什麼問題，20 支真實 AI 任務跑下來，**200 題全部通過**。
>
> 第三，把隔離做好，就算工程師不小心寫錯設定，也還有最後一道防線救你。
>
> 當然我們這次也還有一些限制，像是跑在 nested virtualization 環境下，也還沒測到 Kata 配 Firecracker。完整的 code 跟數據都在 GitHub 上，以上是我們的報告，謝謝大家！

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
