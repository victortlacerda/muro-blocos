"""Desenho do modelo que foi gravado, para conferir antes de abrir o Slide."""
from __future__ import annotations

import io
import math

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Rectangle
from matplotlib.patches import Polygon as Pol


def png(m):
    xmin, ymin, xmax = m["contorno"]
    ter, g, b = m["geo"]["terreno_pts"], m["circulo"], m["busca"]
    ymax = max([y for _, y in ter] + [y for _, y in m["geo"]["na_pts"]])
    lim = [xmin, ymin, xmax, ymax]
    if b.get("grelha"):
        gr = b["grelha"]
        lim = [min(xmin, gr[0]), ymin, max(xmax, gr[2]), max(ymax, gr[3])]
    larg, alt = lim[2] - lim[0], lim[3] - lim[1]
    fig = Figure(figsize=(9, min(max(9 * alt / larg * 0.85 + 1.2, 3.5), 9)), dpi=130, layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    for r in m["geo"]["regioes"]:
        ax.add_patch(Pol(r["aneis"][0], closed=True, fc=m["materiais"][r["material"]]["cor"], ec="none"))
    v = m["geo"]["vertices"]
    for cad in m["geo"]["divisas"]:
        ax.plot(*zip(*(v[i - 1] for i in cad)), color="0.35", lw=0.8)
    ax.add_patch(Pol([v[i - 1] for i in m["geo"]["contorno"]], closed=True, fc="none", ec="k", lw=1.3))
    leg = [Patch(fc=x["cor"], ec="0.4", label=x["nome"] + (" (Infinite Strength)" if x.get("infinito") else "")) for x in m["materiais"].values()]
    if m["geo"]["na_pts"]:
        leg += ax.plot(*zip(*m["geo"]["na_pts"]), color="#1565c0", lw=1.6, ls="--", label="NA (Water Table)")
    h = 0.035 * larg
    for i, f in enumerate(m["forcas"]):
        ax.add_patch(Pol([(f["x1"], f["y1"]), (f["x2"], f["y2"]), (f["x2"], f["y2"] + h), (f["x1"], f["y1"] + h)], closed=True, fc="#f8d7d7", ec="#c62828", lw=0.8))
    if m["forcas"]:
        leg.append(Patch(fc="#f8d7d7", ec="#c62828", label="; ".join(dict.fromkeys(f["nome"] for f in m["forcas"]))))
    if b.get("grelha"):
        ax.add_patch(Rectangle(gr[:2], gr[2] - gr[0], gr[3] - gr[1], fc="none", ec="#6a1b9a", ls="--", lw=1))
        leg.append(Patch(fc="none", ec="#6a1b9a", ls="--", label=f"Grelha de centros {gr[4]} × {gr[5]}"))
    if b.get("foco"):
        leg += ax.plot(*zip(*b["foco"]), color="#e65100", lw=1.6, label="Linha de foco (Focus: Line)")
    if g:
        xs = [g["x1"] + (g["x2"] - g["x1"]) * i / 80 for i in range(81)]
        ax.plot(xs, [g["yc"] - math.sqrt(max(g["r"] ** 2 - (x - g["xc"]) ** 2, 0)) for x in xs], color="#1b7a3d", lw=1.2, ls=":")
        leg += ax.plot([g["xc"]], [g["yc"]], "+", color="#1b7a3d", label=f"Círculo crítico do cálculo manual, FS = {g['FS']:.2f}".replace(".", ","))
    ax.set_aspect("equal")
    ax.set_xlim(lim[0] - 0.02 * larg, lim[2] + 0.02 * larg)
    ax.set_ylim(lim[1] - 0.02 * alt, lim[3] + 0.06 * alt)
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m), zero no topo do muro")
    fig.legend(handles=leg, loc="outside lower center", ncols=2, fontsize=8, frameon=False)
    out = io.BytesIO()
    fig.savefig(out, format="png")
    return out.getvalue()
