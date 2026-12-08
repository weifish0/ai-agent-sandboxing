import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";
import { loadFont as loadSerif } from "@remotion/google-fonts/NotoSerif";

const inter = loadInter("normal", { weights: ["400", "600", "700"], subsets: ["latin"] });
const mono = loadMono("normal", { weights: ["400", "600"], subsets: ["latin"] });
const serif = loadSerif("normal", { weights: ["400", "700"], subsets: ["latin"] });
// CJK glyphs: the macOS system fonts (render host). Google-hosted Noto CJK needs ~300 requests.
const CJK = `"PingFang TC", "Noto Sans TC", "Microsoft JhengHei"`;
const CJK_SERIF = `"Songti TC", "Noto Serif TC", "PMingLiU"`;

export const FONT = `${inter.fontFamily}, ${CJK}, sans-serif`;
export const MONO = `${mono.fontFamily}, ${CJK}, monospace`;
/** Headlines and big numbers, matching the slide deck (slides/deck.css). */
export const SERIF = `${serif.fontFamily}, ${CJK_SERIF}, serif`;

/** Same tokens as slides/deck.css: warm paper, ink text, one accent, runtime family colours. */
export const C = {
  bg: "#fbfaf6",
  paper2: "#f3f1ea",
  card: "#ffffff",
  line: "#d8d4c8",
  text: "#1d1e22",
  ink2: "#3a3c43",
  muted: "#6b6e76",
  accent: "#1f3a5f",
  container: "#c2410c",
  gvisor: "#0f766e",
  microvm: "#6d28d9",
  native: "#9ca3af",
  danger: "#b42318",
  ok: "#1f7a3f",
  term: "#16181d",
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
