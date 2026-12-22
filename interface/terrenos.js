// Figuras do terreno atrás do muro, na ordem do quadro Terrain do GEO5. Par de muro/terreno.py (mesmos tipos).
"use strict";
window.Terrenos = {
  icone(tipo) {
    const P = {plano: [[3.2, 0]], inclinado: [[3.2, 1.4]], sobe: [[1.4, 1], [3.2, 1]], desce: [[1.2, -.8], [3.2, -.8]],
      plano_sobe: [[.8, 0], [1.9, 1], [3.2, 1]], sobe_desce: [[.4, 0], [1, .9], [1.9, .9], [2.5, .2], [3.2, .2]],
      berma: [[.4, 0], [1, .7], [1.8, .7], [2.4, 1.4], [3.2, 1.4]], plano_desce: [[.8, 0], [1.8, -.8], [3.2, -.8]],
      parede: [[1.7, 0], [1.7, -1.1], [3.2, -1.1]], sobe_parede: [[.4, 0], [1, .8], [2, .8], [2, -.7], [3.2, -.7]],
      pontos: [[.6, .4], [1.2, .2], [1.8, .9], [2.4, .6], [3.2, 1.1]]}[tipo];
    const X = (x) => ((x + .9) / 4.1 * 54).toFixed(1), Y = (y) => ((1.7 - y) / 3.5 * 38).toFixed(1);
    const l = [[-.9, -1.6], [0, -1.6], [0, 0], ...P], s = (q) => q.map(([x, y]) => `${X(x)},${Y(y)}`).join(" ");
    const xp = tipo === "parede" ? 1.7 : tipo === "sobe_parede" ? 2 : null, yp = tipo === "parede" ? 0 : .8;
    const muro = (x, y) => `<rect x="${X(x) - 2}" y="${Y(y)}" width="4" height="${Y(-1.6) - Y(y)}" fill="#d9897f" stroke="#333" stroke-width=".6"/>`;
    return `<svg viewBox="0 0 54 38" width="54" height="38"><polygon points="${s([...l, [3.2, -1.8], [-.9, -1.8]])}" fill="#f3e2b0"/>`
      + `<polyline points="${s(l)}" fill="none" stroke="#7a5b16" stroke-width="1.4"/>${muro(0, 0)}${xp === null ? "" : muro(xp, yp)}</svg>`;
  },
};
