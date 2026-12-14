// The orb: a soft, living blob. state = idle | listening | thinking | speaking
const MOODS = {
  calm: [106, 168, 255], happy: [255, 196, 107], curious: [124, 240, 200],
  concerned: [180, 156, 255], playful: [255, 143, 199], thoughtful: [143, 179, 217],
};

export class Orb {
  constructor(canvas) {
    this.c = canvas; this.ctx = canvas.getContext("2d");
    this.state = "idle"; this.level = 0; this.shown = 0;
    this.color = [...MOODS.calm]; this.target = [...MOODS.calm];
    this.t = 0; this.spin = 0;
    addEventListener("resize", () => this.resize()); this.resize();
    requestAnimationFrame((ts) => this.frame(ts));
  }
  resize() {
    const d = devicePixelRatio || 1;
    this.c.width = innerWidth * d; this.c.height = innerHeight * d;
    this.ctx.setTransform(d, 0, 0, d, 0, 0);
  }
  setMood(m) { if (MOODS[m]) this.target = [...MOODS[m]]; }
  setLevel(v) { this.level = Math.min(1, v); }

  frame(ts) {
    const dt = Math.min(0.05, (ts - (this.last || ts)) / 1000); this.last = ts; this.t += dt;
    const { ctx } = this, w = innerWidth, h = innerHeight, cx = w / 2, cy = h * 0.44;
    for (let i = 0; i < 3; i++) this.color[i] += (this.target[i] - this.color[i]) * dt * 1.5;
    this.shown += (this.level - this.shown) * Math.min(1, dt * 14);

    const s = this.state, L = this.shown;
    const breath = Math.sin(this.t * (s === "idle" ? 0.9 : 1.6)) * 0.03;
    const scale = 1 + breath + (s === "listening" ? 0.05 + L * 0.25 : 0) + (s === "speaking" ? L * 0.22 : 0);
    const wobble = s === "thinking" ? 0.07 : s === "speaking" ? 0.04 + L * 0.1 : s === "listening" ? 0.03 + L * 0.08 : 0.025;
    this.spin += dt * (s === "thinking" ? 2.2 : 0.3);
    const R = Math.min(w, h) * 0.17 * scale;
    const [r, g, b] = this.color.map(Math.round);

    ctx.clearRect(0, 0, w, h);
    const halo = ctx.createRadialGradient(cx, cy, R * 0.3, cx, cy, R * 3.2);
    halo.addColorStop(0, `rgba(${r},${g},${b},${0.22 + L * 0.2})`);
    halo.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = halo; ctx.fillRect(0, 0, w, h);

    ctx.globalCompositeOperation = "lighter";
    for (let layer = 0; layer < 3; layer++) {
      ctx.beginPath();
      for (let i = 0; i <= 96; i++) {
        const a = (i / 96) * Math.PI * 2;
        const n = Math.sin(a * 3 + this.t * 1.3 + layer * 2 + this.spin) * 0.5
          + Math.sin(a * 5 - this.t * 0.9 + layer) * 0.3 + Math.sin(a * 2 + this.t * 0.6 - layer) * 0.2;
        const rr = R * (1 - layer * 0.12) * (1 + n * wobble);
        const x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr;
        i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      }
      const grad = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.35, R * 0.05, cx, cy, R * 1.1);
      grad.addColorStop(0, `rgba(255,255,255,${0.35 - layer * 0.08})`);
      grad.addColorStop(0.45, `rgba(${r},${g},${b},${0.5 - layer * 0.12})`);
      grad.addColorStop(1, `rgba(${r * 0.3 | 0},${g * 0.3 | 0},${b * 0.4 | 0},0.05)`);
      ctx.fillStyle = grad; ctx.fill();
    }
    ctx.globalCompositeOperation = "source-over";
    requestAnimationFrame((t2) => this.frame(t2));
  }
}
