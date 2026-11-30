import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";

const inter = loadInter("normal", { weights: ["400", "600", "800"], subsets: ["latin"] });
const mono = loadMono("normal", { weights: ["400", "600"], subsets: ["latin"] });
// CJK glyphs: the macOS system font (render host). Google-hosted Noto Sans TC needs ~300 requests.
const CJK = `"PingFang TC", "Noto Sans TC", "Microsoft JhengHei"`;

export const FONT = `${inter.fontFamily}, ${CJK}, sans-serif`;
export const MONO = `${mono.fontFamily}, ${CJK}, monospace`;

export const C = {
  bg: "#0b1020",
  card: "#151d3b",
  line: "#26305a",
  text: "#e8ecf8",
  muted: "#9aa5c8",
  container: "#f5a524",
  gvisor: "#2dd4bf",
  microvm: "#a78bfa",
  native: "#94a3b8",
  danger: "#f87171",
  ok: "#4ade80",
};

export const FAMILY: Record<string, keyof typeof C> = {
  native: "native",
  runc: "container",
  runsc: "gvisor",
  "runsc-kvm": "gvisor",
  "kata-clh": "microvm",
  "kata-qemu": "microvm",
  "kata-dragonball": "microvm",
  firecracker: "microvm",
};

export const SHORT: Record<string, string> = {
  native: "Native",
  runc: "runc",
  runsc: "gVisor systrap",
  "runsc-kvm": "gVisor KVM",
  "kata-clh": "Kata · CLH",
  "kata-qemu": "Kata · QEMU",
  "kata-dragonball": "Kata · Dragonball",
  firecracker: "Firecracker",
};

export const ORDER = Object.keys(SHORT);
