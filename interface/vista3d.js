"use strict";
/* Vista 3D sem biblioteca: sólidos prismáticos (polígono x–z extrudado em y), com z-buffer. Arrastar gira, a roda aproxima.
   solidos: [{pts: [[x, z]...], y: [y1, y2], cor: "#rrggbb", grupo}], linhas: [{a: [x, y, z], b: [x, y, z], cor}] (z para baixo) */
class Vista3D {
  constructor(canvas) {
    this.c = canvas; this.az = -0.65; this.el = 0.42; this.zoom = 0.9; this.ocultos = new Set();
    let p = null;
    canvas.onpointerdown = (e) => { p = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); };
    canvas.onpointerup = canvas.onpointercancel = () => { p = null; };
    canvas.onpointermove = (e) => {
      if (!p) return;
      this.girar((e.clientX - p[0]) * 0.01, (e.clientY - p[1]) * 0.01);
      p = [e.clientX, e.clientY];
    };
    canvas.onwheel = (e) => { e.preventDefault(); this.zoom = Math.min(6, Math.max(0.4, this.zoom * (e.deltaY < 0 ? 1.1 : 0.9))); this.pedir(); };
    canvas.onkeydown = (e) => {
      const d = {ArrowLeft: [-0.1, 0], ArrowRight: [0.1, 0], ArrowUp: [0, -0.1], ArrowDown: [0, 0.1]}[e.key];
      if (d) { e.preventDefault(); this.girar(...d); }
    };
  }
  girar(a, e) { this.az += a; this.el = Math.min(1.5, Math.max(-0.3, this.el + e)); this.pedir(); }
  pedir() { if (!this.fila) this.fila = requestAnimationFrame(() => { this.fila = 0; this.desenhar(); }); }
  definir(solidos, linhas) {
    this.tri = []; this.arestas = []; const lim = [[1e9, -1e9], [1e9, -1e9], [1e9, -1e9]];
    for (const s of solidos) {
      const [y1, y2] = s.y, p = s.pts.filter((v, i, a) => { const w = a[(i + 1) % a.length]; return Math.hypot(v[0] - w[0], v[1] - w[1]) > 1e-9; });
      let area = 0; p.forEach((v, i) => { const w = p[(i + 1) % p.length]; area += v[0] * w[1] - w[0] * v[1]; });
      if (Math.abs(area) < 1e-9) continue;
      if (area < 0) p.reverse();
      const P = (v, y) => [v[0], y, v[1]], g = s.grupo, cor = [1, 3, 5].map((k) => parseInt(s.cor.slice(k, k + 2), 16));
      for (const [a, b, c] of Vista3D.triangular(p)) for (const y of [y1, y2]) this.tri.push({v: [P(a, y), P(b, y), P(c, y)], cor, g});
      p.forEach((v, i) => {
        const w = p[(i + 1) % p.length], q = [P(v, y1), P(w, y1), P(w, y2), P(v, y2)];
        this.tri.push({v: [q[0], q[1], q[2]], cor, g}, {v: [q[0], q[2], q[3]], cor, g});
        this.arestas.push({a: q[0], b: q[1], g}, {a: q[3], b: q[2], g}, {a: q[0], b: q[3], g});
        for (const t of q) t.forEach((n, k) => { lim[k][0] = Math.min(lim[k][0], n); lim[k][1] = Math.max(lim[k][1], n); });
      });
    }
    for (const l of linhas) this.arestas.push({a: l.a, b: l.b, g: l.grupo, cor: [1, 3, 5].map((k) => parseInt(l.cor.slice(k, k + 2), 16)), frente: l.frente});
    this.centro = lim.map(([a, b]) => (a + b) / 2); this.raio = Math.hypot(...lim.map(([a, b]) => b - a)) / 2 || 1;
    this.pedir();
  }
  static triangular(p) {          // corte de orelhas; polígono simples, sentido positivo
    const v = p.slice(), out = [], cz = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    let voltas = 0;
    while (v.length > 3 && voltas++ < 2000) {
      let achou = false;
      for (let i = 0; i < v.length; i++) {
        const a = v[(i + v.length - 1) % v.length], b = v[i], c = v[(i + 1) % v.length], k = cz(a, b, c);
        if (Math.abs(k) < 1e-12) { v.splice(i, 1); achou = true; break; }
        if (k < 0 || v.some((q) => q !== a && q !== b && q !== c && cz(a, b, q) > 1e-12 && cz(b, c, q) > 1e-12 && cz(c, a, q) > 1e-12)) continue;
        out.push([a, b, c]); v.splice(i, 1); achou = true; break;
      }
      if (!achou) break;
    }
    if (v.length >= 3) out.push([v[0], v[1], v[2]]);
    return out;
  }
  desenhar() {
    if (!this.tri) return;
    const W = this.c.width, H = this.c.height, ctx = this.c.getContext("2d"), im = ctx.createImageData(W, H), D = im.data;
    const zb = new Float32Array(W * H).fill(1e9), ca = Math.cos(this.az), sa = Math.sin(this.az), ce = Math.cos(this.el), se = Math.sin(this.el);
    const e = Math.min(W, H) * 0.56 * this.zoom / this.raio, [cx, cy, cz] = this.centro;
    D.fill(255);
    // câmera na frente do muro (x negativo), olhando para o aterro e um pouco de cima
    const pr = ([x, y, z]) => {
      const X = x - cx, Y = y - cy, Z = z - cz, u = Y * ca - X * sa, w = X * ca + Y * sa;
      return [W / 2 + u * e, H / 2 + (Z * ce - w * se) * e, w * ce + Z * se];
    };
    const luz = [-0.62, -0.35, -0.70];
    for (const t of this.tri) {
      if (this.ocultos.has(t.g)) continue;
      const [A, B, C] = t.v, p = [B[0] - A[0], B[1] - A[1], B[2] - A[2]], q = [C[0] - A[0], C[1] - A[1], C[2] - A[2]];
      const n = [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]], m = Math.hypot(...n) || 1;
      const f = 0.55 + 0.45 * Math.abs((n[0] * luz[0] + n[1] * luz[1] + n[2] * luz[2]) / m);
      const a = pr(A), b = pr(B), c = pr(C), det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
      if (Math.abs(det) < 1e-9) continue;
      const x1 = Math.max(0, Math.ceil(Math.min(a[0], b[0], c[0]))), x2 = Math.min(W - 1, Math.floor(Math.max(a[0], b[0], c[0])));
      const y1 = Math.max(0, Math.ceil(Math.min(a[1], b[1], c[1]))), y2 = Math.min(H - 1, Math.floor(Math.max(a[1], b[1], c[1])));
      for (let y = y1; y <= y2; y++) for (let x = x1; x <= x2; x++) {
        const r = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / det, s = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / det;
        if (r < -1e-6 || s < -1e-6 || r + s > 1.000001) continue;
        const z = a[2] + r * (b[2] - a[2]) + s * (c[2] - a[2]), k = y * W + x;
        if (z < zb[k]) { zb[k] = z; D[4 * k] = t.cor[0] * f; D[4 * k + 1] = t.cor[1] * f; D[4 * k + 2] = t.cor[2] * f; }
      }
    }
    for (const l of this.arestas) {
      if (this.ocultos.has(l.g)) continue;
      const a = pr(l.a), b = pr(l.b), n = Math.min(4000, Math.ceil(Math.max(Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])))) || 1, cor = l.cor ?? [40, 40, 40], g = l.cor ? 1 : 0;
      for (let i = 0; i <= n; i++) {
        const x = Math.round(a[0] + (b[0] - a[0]) * i / n), y = Math.round(a[1] + (b[1] - a[1]) * i / n), z = a[2] + (b[2] - a[2]) * i / n - this.raio * 0.004;
        for (let d = 0; d <= g; d++) {
          const k = y * W + x + d;
          if (x >= 0 && x + d < W && y >= 0 && y < H && (l.frente || z < zb[k])) { D[4 * k] = cor[0]; D[4 * k + 1] = cor[1]; D[4 * k + 2] = cor[2]; }
        }
      }
    }
    ctx.putImageData(im, 0, 0);
  }
}
