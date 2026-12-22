"""Croquis e gráficos do muro de blocos (PNG, sem abrir janela)."""
from __future__ import annotations

from . import estilo_fig as EF
from . import geometria as G
from .caso import GAMMA_W


def br(v, n=2):
    return "–" if v is None else f"{v:.{n}f}".replace(".", ",")


def _salvar(fig, arq):
    fig.savefig(arq, dpi=170, bbox_inches="tight")
    EF.plt().close(fig)
    return str(arq)


def _cota(ax, a, b, txt, vertical=False):
    ax.annotate("", xy=a, xytext=b, arrowprops=dict(arrowstyle="<->", lw=.7, color=EF.CINZA_ESC))
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    ax.text(x - .04 if vertical else x, y if vertical else y + .05, txt, ha="right" if vertical else "center",
            va="center" if vertical else "top", fontsize=8, rotation=90 if vertical else 0)


def secao(c, r, arq):
    """Seção em escala com solo, blocos, armadura, sobrecarga, água, forças e tensões na base."""
    plt = EF.plt()
    from matplotlib.patches import Polygon as Pol, Rectangle as Ret
    fig, ax = plt.subplots(figsize=(8, 6))
    B, H, bp, tb, x0 = c["B"], c["H"], c["bp"], c["tb"], c["bp"] + c["t"]
    x1, x2, topo, fundo = G.limites(c)
    for _, cor, p in G.solo(c):
        ax.add_patch(Pol(p, fc=cor, ec=EF.CINZA, lw=.4))
    for i, cm in enumerate(c["camadas"]):
        if cm["z1"] < fundo:
            z = max(cm["z1"], -G.y_terreno(c["terreno"], x2 - x0)) if i == 0 else cm["z1"]
            ax.text(x2 - .05, z + .06, cm["nome"], ha="right", va="top", fontsize=8)
    for _, cor, p in G.muro(c):
        ax.add_patch(Pol(p, fc=cor, ec="k", lw=.8))
    for k, (xa, za, xb, zb) in enumerate(G.barras(c)):
        ax.plot([xa, xb], [za, zb], color=EF.AZUL, lw=1.6, label=None if k else "armadura")
    zter = lambda x: -G.y_terreno(c["terreno"], x - x0)      # noqa: E731
    if c["q"]:
        for k in range(12):
            x = x0 + (x2 - x0) * (k + .5) / 12
            ax.annotate("", xy=(x, zter(x)), xytext=(x, zter(x) - .09 * H), arrowprops=dict(arrowstyle="->", lw=.7))
        ax.text((x0 + x2) / 2, topo - .11 * H, f"q = {br(c['q'], 1)} kPa", ha="center", fontsize=9)
    if c["zw"] is not None and c["zw"] < fundo:
        ax.plot([x0, x2], [c["zw"]] * 2, color="#1f77ff", ls="--", lw=1.2, label="nível d'água")
    ax.plot([B, B], [zter(B), H], color=EF.VERMELHO, ls=":", lw=1.2, label="plano do empuxo")
    e = r["est"]["empuxo"]
    zE = H - e["M"] / e["F"] if e["F"] else H
    ax.annotate(f"{br(e['F'], 1)} kN/m", xy=(B, zE), xytext=(B + .3 * H, zE), color=EF.VERMELHO, fontsize=9, va="center",
                arrowprops=dict(arrowstyle="-|>", color=EF.VERMELHO, lw=2))
    b = r["est"]["base"]
    esc = .2 * H / b["sigma"]
    xs = 0 if b["e"] >= 0 else B - b["larg"]
    ax.add_patch(Ret((xs, H), b["larg"], b["sigma"] * esc, fc=EF.VERDE, alpha=.35, ec=EF.VERDE))
    ax.text(xs + b["larg"] / 2, H + b["sigma"] * esc / 2, f"σ = {br(b['sigma'], 1)} kPa", ha="center", va="center", fontsize=8)
    y = fundo - .08 * H
    _cota(ax, (0, y), (bp, y), br(bp))
    _cota(ax, (bp, y), (bp + tb, y), br(tb))
    if c["bt"]:
        _cota(ax, (bp + tb, y), (B, y), br(c["bt"]))
    _cota(ax, (bp - .12, 0), (bp - .12, c["Hp"]), br(c["Hp"]), True)
    _cota(ax, (-.12, c["Hp"]), (-.12, H), br(c["hs"]), True)
    ax.set_xlim(x1, x2)
    ax.set_ylim(fundo, topo - .2 * H)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("z (m)")
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.1), ncol=3, fontsize=8)
    return _salvar(fig, arq)


def _maximo(ax, x, y, txt, cor):
    ax.plot([x], [y], "o", color=cor, ms=4)
    ax.annotate(txt, (x, y), xytext=(-12, 10), textcoords="offset points", fontsize=8, ha="right",
                bbox=dict(fc="white", ec="none", alpha=.85, pad=1))


def empuxos(c, r, arq):
    plt = EF.plt()
    fig, ax = plt.subplots(figsize=(5.5, 5))
    xs, zs = [], []
    lin = c["plano"] or r["est"]["metodo"] == "retas"
    for a, s1, b, s2 in r["diagrama"]:
        xs += [s1, s2] if lin else [s1]          # na cunha, a tensão média do trecho vale no meio dele
        zs += [a, b] if lin else [(a + b) / 2]
    ax.fill_betweenx(zs, xs, color=EF.VERMELHO, alpha=.15)
    ax.plot(xs, zs, color=EF.VERMELHO, label="solo e sobrecarga")
    k = max(range(len(xs)), key=lambda i: xs[i])
    _maximo(ax, xs[k], zs[k], f"{br(xs[k])} kPa, z = {br(zs[k])} m", EF.VERMELHO)
    if c["zw"] is not None and c["zw"] < c["H"]:
        u = GAMMA_W * (c["H"] - c["zw"])
        ax.plot([0, u], [c["zw"], c["H"]], color=EF.AZUL, label="água")
        _maximo(ax, u, c["H"], f"{br(u)} kPa, z = {br(c['H'])} m", EF.AZUL)
    ax.set_ylim(c["H"] * 1.02, min(zs[0], 0))
    ax.set_xlim(left=0)
    ax.set_xlabel("Tensão horizontal (kPa)")
    ax.set_ylabel("z (m)")
    ax.grid(True)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.13), ncol=2, fontsize=8)
    return _salvar(fig, arq)


def esforcos(c, r, arq):
    """M_d e V_d em cada junta contra a resistência."""
    plt = EF.plt()
    fig, axs = plt.subplots(1, 2, figsize=(8.5, 4.5), sharey=True)
    js = r["juntas"]
    zs = [j["h"] for j in js]
    for ax, s, res, un in ((axs[0], "Md", "M_Rd", "kN·m/m"), (axs[1], "Vd", "V_Rd", "kN/m")):
        ax.plot([j[s] for j in js] + [0], zs + [0], "o-", ms=3, color=EF.VERMELHO, label=f"{s[0]}$_d$")
        ax.plot([j[res] for j in js], zs, "s--", ms=3, color=EF.VERDE, label=f"{s[0]}$_{{Rd}}$")
        k = max(js, key=lambda j: j[s])
        _maximo(ax, k[s], k["h"], f"{br(k[s])} {un}\nz = {br(k['h'])} m", EF.VERMELHO)
        ax.set_xlabel(f"{s[0]} ({un})")
        ax.grid(True)
        ax.set_xlim(left=0)
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.14), ncol=2, fontsize=8)
    axs[0].set_ylim(c["Hb"] * 1.03, 0)
    axs[0].set_ylabel("z da junta (m)")
    return _salvar(fig, arq)
