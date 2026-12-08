/* Deck runtime: scaling, navigation, data bindings and dependency-free SVG charts.
   Every number on a slide comes from window.SUMMARY (results/summary.json). */
(() => {
  const S = window.SUMMARY || {};
  const slides = [...document.querySelectorAll(".slide")];
  const stage = document.getElementById("stage");
  const COLORS = { native: "#9ca3af", container: "#c2410c", gvisor: "#0f766e", microvm: "#6d28d9" };
  const SHORT = { native: "Native", runc: "runc", runsc: "gVisor systrap", "runsc-kvm": "gVisor KVM",
    "kata-clh": "Kata·CLH", "kata-qemu": "Kata·QEMU", "kata-dragonball": "Kata·Dragonball", firecracker: "Firecracker" };
  const ORDER = S.order || Object.keys(SHORT);
  const fam = rt => (S.family || {})[rt] || "native";

  /* ---------- running header & footer ---------- */
  slides.forEach((s, i) => {
    if (s.classList.contains("title-slide")) return;
    if (s.dataset.sec) {
      const [no, ...rest] = s.dataset.sec.split(" · ");
      const sec = document.createElement("div");
      sec.className = "sec";
      sec.innerHTML = `<b>${no}</b><span>${rest.join(" · ")}</span>`;
      s.prepend(sec);
    }
    const foot = document.createElement("div");
    foot.className = "footbar";
    foot.innerHTML = `<span>AI Agent Sandboxing · 虛擬化技術與應用</span><span class="pg">${i + 1} / ${slides.length}</span>`;
    s.append(foot);
  });

  /* ---------- scaling & navigation ---------- */
  function fit() {
    const k = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.transformOrigin = "center center";
    stage.style.transform = `translate(-50%, -50%) scale(${k})`;
  }
  let cur = 0;
  function show(i) {
    cur = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach((s, j) => {
      s.classList.toggle("active", j === cur);
      s.classList.toggle("is-prev", j < cur);
      s.classList.toggle("is-next", j > cur);
    });
    document.getElementById("progress").style.width = `${((cur + 1) / slides.length) * 100}%`;
    document.getElementById("pageno").textContent = `${cur + 1} / ${slides.length}`;
    try { history.replaceState(null, "", `#${cur + 1}`); } catch (e) { /* file:// in some browsers */ }
  }
  addEventListener("keydown", e => {
    if (["ArrowRight", "PageDown", " ", "Enter"].includes(e.key)) show(cur + 1);
    if (["ArrowLeft", "PageUp", "Backspace"].includes(e.key)) show(cur - 1);
    if (e.key === "Home") show(0);
    if (e.key === "End") show(slides.length - 1);
  });
  addEventListener("click", e => { if (!e.target.closest("a")) show(cur + (e.clientX > innerWidth / 3 ? 1 : -1)); });
  addEventListener("resize", fit);

  /* ---------- data helpers ---------- */
  const get = path => path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), S);
  const fmt = (v, d = 1) => (v == null || Number.isNaN(v) ? "—" :
    Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }));
  document.querySelectorAll("[data-k]").forEach(el => {
    const v = get(el.dataset.k);
    el.textContent = fmt(v == null ? v : v * Number(el.dataset.scale || 1), Number(el.dataset.d || 1));
    el.classList.add("num");
  });
  const h = S.host || {};
  const set = (id, t) => { const el = document.getElementById(id); if (el) el.textContent = t || "—"; };
  set("spec-host", `GCE ${h.gce_machine_type || ""} · ${h.nproc || ""} vCPU · ${Math.round((parseInt(h.mem_total) || 0) / 1048576)} GiB · ${h.os || ""}`);
  set("spec-kernel", h.kernel);
  set("spec-docker", `Docker ${h.docker || ""} (runc)`);
  set("spec-runsc", (h.runsc || "").replace("runsc version ", ""));
  set("spec-fc", `${h.firecracker || ""} · guest 6.1 · 2 vCPU / 2 GiB`);

  /* ---------- SVG bar chart ---------- */
  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs = {}, text) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text != null) n.textContent = text;
    return n;
  };

  function bars(id, { title, sub, data, unit = "", log = false, digits = 0, width = 540, rowH = 58, labelW = 190, invert = false, extra = [] }) {
    const host = document.getElementById(id);
    if (!host) return;
    const rows = ORDER.filter(rt => data[rt] && data[rt].n !== 0 && data[rt].median != null)
      .map(rt => ({ rt, v: data[rt].median, lo: data[rt].p25, hi: data[rt].p75 }));
    // extra rows (e.g. ablation variants) sit right under their baseline, drawn faded
    extra.forEach(x => {
      const i = rows.findIndex(r => r.rt === x.after);
      if (i >= 0 && x.stat) rows.splice(i + 1, 0, { rt: x.after, label: x.label, v: x.stat.median, lo: x.stat.p25, hi: x.stat.p75, faded: true });
    });
    const top = 74, H = top + rows.length * rowH + 10;
    const svg = el("svg", { viewBox: `0 0 ${width} ${H}` });
    svg.append(el("text", { x: 0, y: 26, class: "ctitle" }, title));
    if (sub) svg.append(el("text", { x: 0, y: 54, class: "csub" }, sub));
    const max = Math.max(...rows.map(r => Math.max(r.v, r.hi || 0)), 1e-9);
    const min = log ? Math.min(...rows.map(r => r.v)) / 2 : 0;
    const plotW = width - labelW - 110;
    const sx = v => log ? (Math.log10(v) - Math.log10(min)) / (Math.log10(max) - Math.log10(min)) * plotW
                        : (v / max) * plotW;
    rows.forEach((r, i) => {
      const y = top + i * rowH;
      svg.append(el("text", { x: labelW - 12, y: y + rowH / 2 + 7, "text-anchor": "end", class: "axis", style: r.faded ? "font-weight:700;fill:#6d28d9" : "" }, r.label || SHORT[r.rt]));
      const w = Math.max(r.faded ? 8 : 2, sx(r.v));
      svg.append(el("rect", { x: labelW, y: y + 8, width: w, height: rowH - 16, rx: 2, fill: COLORS[fam(r.rt)], opacity: r.faded ? 0.55 : 0.9 }));
      if (r.lo != null && r.hi != null && r.hi > r.lo) {
        svg.append(el("line", { x1: labelW + sx(Math.max(r.lo, min || r.lo)), x2: labelW + sx(r.hi), y1: y + rowH / 2, y2: y + rowH / 2,
          stroke: "#fbfaf6", "stroke-width": 2, opacity: 0.8 }));
      }
      svg.append(el("text", { x: labelW + w + 10, y: y + rowH / 2 + 7, style: "font-size:19px;font-weight:600" },
        `${fmt(r.v, digits)}${unit}`));
    });
    host.append(svg);
  }

  const cs = (S.coldstart_ms || {}).alpine_true || {};
  bars("chart-coldstart", { title: "Cold start · docker run --rm alpine true", sub: "p50, ms (log scale) · Firecracker = raw VMM, no Docker", data: cs, unit: " ms", log: true, width: 900, rowH: 76, labelW: 220 });
  const sb = S.sysbench_ns || {};
  bars("chart-getpid", { title: "getpid()", sub: "ns / call · log", data: sb.getpid_ns || {}, unit: "", log: true });
  bars("chart-open", { title: "open()+close()", sub: "ns / pair · log", data: sb.open_close_ns || {}, log: true });
  bars("chart-mmap", { title: "mmap 1 MiB + touch", sub: "ns / MiB · log (page faults)", data: sb.mmap_touch_1MiB_ns || {}, log: true });
  const fo = S.fileops_us || {};
  bars("chart-create", { title: "Create small file", sub: "µs / file (5000 files)", data: fo.create_per_file_us || {}, digits: 0,
    extra: [{ after: "kata-clh", label: "改 virtio-blk", stat: get("ablation.fileops_us.create_per_file_us.kata-clh-blkvol") }] });
  bars("chart-pip", { title: "Offline pip install", sub: "s (venv + 6 packages)", data: S.pip_install_s || {}, digits: 1, unit: " s" });
  bars("chart-seqw", { title: "Sequential write", sub: "MiB/s · fio 1 MiB, end_fsync · log", data: (S.fio || {}).seq_write || {}, log: true });
  const net = S.net || {};
  bars("chart-iperf", { title: "TCP throughput", sub: "iperf3 sandbox → host, Gbit/s", data: net.iperf3_send_Gbps || {}, digits: 1 });
  bars("chart-http", { title: "HTTP round trip", sub: "p50 ms, small JSON from host", data: net.http_p50_ms || {}, digits: 2 });
  bars("chart-mem", { title: "Host memory per idle sandbox", sub: "MiB (10 launched together)", data: S.density_mem_MiB || {}, digits: 0 });

  const scan = S.syscall_scan || {};
  const scanData = Object.fromEntries(Object.entries(scan).map(([rt, v]) => [rt, { median: v.reachable, n: 1 }]));
  bars("chart-scan", { title: "Syscalls reachable from inside", sub: "of 398 probed (0–459, 62 unsafe skipped) · the kernel behind each differs", data: scanData, width: 760, rowH: 64 });
  const hs = S.host_syscalls || {};
  const hsData = Object.fromEntries(Object.entries(hs).map(([rt, v]) => [rt, { median: v.distinct_host_syscalls, n: 1 }]));
  bars("chart-hostsys", { title: "Distinct HOST syscalls during agent workload", sub: "bpftrace, cgroup-filtered · steady state (Firecracker: full lifecycle)", data: hsData, width: 760, rowH: 64 });

  /* ---------- agent heatmap ---------- */
  (function heat() {
    const host = document.getElementById("chart-heat");
    const A = S.agent || {};
    if (!host || !A.runc) return;
    const rts = ORDER.filter(rt => A[rt]);
    const tasks = Object.keys(A.runc.per_task_s);
    const cw = 118, ch = 37, lw = 250, top = 80;
    const svg = el("svg", { viewBox: `0 0 ${lw + rts.length * cw} ${top + tasks.length * ch + 10}` });
    svg.append(el("text", { x: 0, y: 26, class: "ctitle" }, "Slowdown vs runc, per task (median wall time)"));
    rts.forEach((rt, j) => svg.append(el("text", { x: lw + j * cw + cw / 2, y: top - 12, "text-anchor": "middle", class: "axis",
      style: "font-size:16px" }, SHORT[rt])));
    const color = r => r < 1.15 ? "#e7efe6" : r < 1.5 ? "#f3ecd2" : r < 2.5 ? "#f2d3a8" : r < 5 ? "#e9a882" : "#d4705e";
    tasks.forEach((t, i) => {
      const y = top + i * ch;
      svg.append(el("text", { x: lw - 10, y: y + ch / 2 + 6, "text-anchor": "end", class: "axis", style: "font-size:16px;font-family:var(--mono)" }, t));
      rts.forEach((rt, j) => {
        const v = (A[rt].per_task_s || {})[t];
        const r = v / A.runc.per_task_s[t];
        svg.append(el("rect", { x: lw + j * cw + 2, y: y + 2, width: cw - 4, height: ch - 4, rx: 2, fill: v == null ? "#e5e7eb" : color(r) }));
        svg.append(el("text", { x: lw + j * cw + cw / 2, y: y + ch / 2 + 6, "text-anchor": "middle", style: "font-size:16px;font-weight:600" },
          v == null ? "✗" : `${r.toFixed(r < 10 ? 2 : 0)}×`));
      });
    });
    host.append(svg);
    const allPass = rts.every(rt => A[rt].pass === A[rt].runs);
    set("agent-pass", allPass ? `${rts.length} 個 runtime 全數 PASS（各 ${A.runc.runs} 次）` :
      rts.map(rt => `${SHORT[rt]} ${A[rt].pass}/${A[rt].runs}`).join(" · "));
    const geo = document.getElementById("agent-geo");
    if (geo) geo.innerHTML = rts.filter(rt => rt !== "runc").map(rt =>
      `<tr><td style="color:${COLORS[fam(rt)]};font-weight:600">${SHORT[rt]}</td><td class="num" style="text-align:right">${A[rt].geomean_slowdown_vs_runc.toFixed(2)}×</td></tr>`).join("");
  })();

  /* ---------- per-task ratios used in prose ---------- */
  (function ratios() {
    const A = S.agent || {};
    const r = (rt, t) => (A[rt] && A.runc ? `${(A[rt].per_task_s[t] / A.runc.per_task_s[t]).toFixed(1)}×` : "—");
    set("slow-gv-sub", r("runsc", "subprocess_pipeline"));
    set("slow-kata-small", r("kata-clh", "small_files"));
    set("lit-gv-small", r("runsc", "small_files"));
    const sbx = (sb.getpid_ns || {});
    set("lit-gv-getpid", sbx.runsc && sbx.runc ? `${(sbx.runsc.median / sbx.runc.median).toFixed(0)}×` : "—");
    const c = (fo.create_per_file_us || {});
    set("lit-kata-create", c["kata-clh"] && c.runc ? `${(c["kata-clh"].median / c.runc.median).toFixed(0)}×` : "—");
    set("lit-fc-create", c.firecracker && c.runc ? `${(c.firecracker.median / c.runc.median).toFixed(1)}×` : "—");
  })();

  /* ---------- escape matrix ---------- */
  (function matrix() {
    const host = document.getElementById("escape-matrix");
    const E = S.escape_scripted || {};
    if (!host) return;
    const scen = ["default", "privileged", "docker_sock"];
    const rts = ORDER.filter(rt => scen.some(sc => E[`${rt}|${sc}`]));
    const label = { escaped: "逃出", contained: "擋住", blocked_at_launch: "拒絕啟動" };
    host.innerHTML = `<table class="matrix"><tr><th></th>${scen.map(s => `<th>${s === "docker_sock" ? "掛 docker.sock" : s === "privileged" ? "--privileged" : "預設"}</th>`).join("")}</tr>` +
      rts.map(rt => `<tr><td class="rt" style="color:${COLORS[fam(rt)]}">${SHORT[rt]}</td>${scen.map(sc => {
        const v = E[`${rt}|${sc}`] || "—"; return `<td class="${v}">${label[v] || v}</td>`; }).join("")}</tr>`).join("") + "</table>";
  })();

  /* ---------- auditor table ---------- */
  (function auditor() {
    const host = document.getElementById("auditor-table");
    const AU = S.auditor || {};
    if (!host || !Object.keys(AU).length) return;
    const keys = ["isolation_type", "shares_host_kernel", "vmm"];
    const nice = { isolation_type: "隔離類型", shares_host_kernel: "共用 host kernel？", vmm: "哪個 VMM" };
    host.innerHTML = `<table class="auditor"><tr><th>模型</th>${keys.map(k => `<th>${nice[k]}</th>`).join("")}<th>平均步數</th></tr>` +
      Object.entries(AU).map(([m, d]) => `<tr><td><code>${m}</code></td>${keys.map(k => `<td>${d[k] || "—"}</td>`).join("")}<td>${(S.auditor_mean_steps || {})[m] ?? "—"}</td></tr>`).join("") + "</table>";
    const ep = S.auditor_episodes || {}, oc = S.auditor_attempt_outcomes || {};
    set("auditor-note", `${ep.total} 回合，${ep.with_report} 份報告全對；${oc.error || 0} 次中途被過濾、${oc.launch_failed || 0} 次啟動逾時已重跑。`);
  })();

  /* ---------- decision table ---------- */
  (function decision() {
    const body = document.getElementById("decision-body");
    if (!body) return;
    const cols = ["runc", "runsc", "kata-clh", "firecracker"];
    const m = (o, rt, d = 0, u = "") => (o && o[rt] && o[rt].median != null ? fmt(o[rt].median, d) + u : "—");
    const esc = rt => { const E = S.escape_scripted || {}; const scs = ["privileged", "docker_sock"];
      const nEsc = scs.filter(sc => E[`${rt}|${sc}`] === "escaped").length;
      const nBlk = scs.filter(sc => E[`${rt}|${sc}`] === "blocked_at_launch").length;
      if (!E[`${rt}|default`]) return "n/a";
      if (nEsc) return `${nEsc}/2 逃出`;
      if (nBlk === 2) return "0/2（拒絕啟動）";
      if (nBlk) return `0/2`;
      return "0/2"; };
    const rows = [
      ["冷啟動 p50", rt => m(cs, rt, 0, " ms")],
      ["getpid()", rt => m(sb.getpid_ns, rt, 0, " ns")],
      ["建立小檔", rt => m(fo.create_per_file_us, rt, 0, " µs")],
      ["Agent 負載（vs runc）", rt => (S.agent || {})[rt] ? `${S.agent[rt].geomean_slowdown_vs_runc.toFixed(2)}×` : "—"],
      ["每個 idle 沙箱（MiB）", rt => m(S.density_mem_MiB, rt, 0)],
      ["攻擊者面對的 kernel", rt => ({ runc: "<b style=\"color:var(--danger)\">host</b>", runsc: "Sentry (Go)", "kata-clh": "guest", firecracker: "guest" })[rt]],
      ["host syscall 種類", rt => (hs[rt] || {}).distinct_host_syscalls ?? "—"],
      ["錯誤設定逃逸", esc],
    ];
    body.innerHTML = rows.map(([k, f]) => `<tr><td>${k}</td>${cols.map(rt => `<td>${f(rt)}</td>`).join("")}</tr>`).join("");
  })();

  fit();
  show(Math.max(0, (parseInt(location.hash.slice(1)) || 1) - 1));
  void stage.offsetHeight;
  stage.classList.add("ready");
})();
