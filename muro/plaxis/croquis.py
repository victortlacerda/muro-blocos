"""Figuras da memória do PLAXIS: modelo, fases, tensões de contato, deslocamentos, esforços e curva da Safety."""
from __future__ import annotations

import math

from .. import croquis as Q
from .. import estilo_fig as EF
from ..croquis import br, _maximo, _salvar
from ..geometria import BLOCO, CONCRETO
from .modelo import fases_previstas

CORES = {"alvenaria": BLOCO, "concreto": CONCRETO}


def _cor(caso, r):
    mats = [m["chave"] for m in caso["camadas"]]
    return CORES.get(r["material"]) or EF.CORES_CAMADAS[mats.index(r["material"]) % len(EF.CORES_CAMADAS)]


def _regioes(ax, caso, ativas=lambda r: True, lw=.5, dente_concreto=True):
    from matplotlib.patches import Polygon as Pol
    for r in caso["regioes"]:
        if ativas(r):
            cor = CONCRETO if r["papel"] == "dente" and dente_concreto else _cor(caso, r)
            ax.add_patch(Pol(r["pts"], fc=cor, ec=EF.CINZA, lw=lw))


def _agua(ax, pts):
    ax.plot(*zip(*pts), color="#1f77ff", ls="--", lw=1.2, label="nível d'água")


def _cargas(ax, caso, passo):
    h = .09 * caso["H"]
    for q in caso["cargas"]:
        (x1, y1), (x2, y2) = q["a"], q["b"]
        n = max(1, round((x2 - x1) / passo))
        for k in range(n):
            f = (k + .5) / n
            x, y = x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
            ax.annotate("", xy=(x, y), xytext=(x, y + h), arrowprops=dict(arrowstyle="->", lw=.6, color="#333399"))


def _legenda(ax, fora=-.13, n=3):
    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="upper center", bbox_to_anchor=(.5, fora), ncol=n, fontsize=8)


def modelo(c, caso, arq):
    """Modelo inteiro em cima e o muro com as interfaces embaixo."""
    plt = EF.plt()
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.5, 9), gridspec_kw={"height_ratios": [1, 1.35]})
    x1, y1, x2, y2 = caso["contorno"]
    H, B = caso["H"], caso["B"]
    for ax in (a1, a2):
        _regioes(ax, caso)
        _cargas(ax, caso, .35 * H if ax is a1 else .18 * H)
        if caso["agua"]:
            _agua(ax, caso["agua"]["fim"])
        for k, a in enumerate(caso["apoios"]):
            ax.plot([a["a"][0], a["b"][0]], [a["a"][1], a["b"][1]], color=EF.VERDE, lw=3, label=None if k else "apoio horizontal")
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
    vistos = set()
    for s in caso["interfaces"]:
        cor, rot = (EF.VERMELHO, "interface da base") if s["material"] == "base" else (EF.AZUL, "interface com o solo")
        a2.plot([s["a"][0], s["b"][0]], [s["a"][1], s["b"][1]], color=cor, lw=2.2, label=None if rot in vistos else rot)
        vistos.add(rot)
    a1.set_xlim(x1, x2)
    a1.set_ylim(y1, y2 + .15 * H)
    for m in caso["camadas"]:
        if min(m["y1"], y2) - m["y2"] > .05 * (y2 - y1):
            a1.text(x2 - .1 * H, (max(m["y2"], y1) + min(m["y1"], y2)) / 2, m["nome"], ha="right", va="center", fontsize=8)
    a2.set_xlim(-.5 * H, B + .8 * H)
    a2.set_ylim(-1.45 * H - c["dente"], y2 + .15 * H)
    _legenda(a2)
    fig.tight_layout()
    return _salvar(fig, arq)


def fases(c, caso, arq):
    """Um quadro para cada fase, com o que está ativo."""
    plt = EF.plt()
    prev = fases_previstas(caso)
    n = len(prev)
    col = 3
    lin = math.ceil(n / col)
    fig, axs = plt.subplots(lin, col, figsize=(8, 1.8 * lin), squeeze=False)
    H, B = caso["H"], caso["B"]
    et = -1
    for ax in axs.flat[n:]:
        ax.axis("off")
    muro = frente = carga = agua = False
    for ax, (nome, _) in zip(axs.flat, prev):
        muro, frente, carga, agua = muro or "muro" in nome, frente or "frente" in nome, carga or "sobrecarga" in nome, agua or "agua" in nome
        if "aterro" in nome:
            et = int(nome.rsplit("_", 1)[1]) - 1
        _regioes(ax, caso, lambda r: r["papel"] in ("fundacao", "dente") or (r["papel"] == "muro" and muro)            # noqa: B023
                 or (r["papel"] == "frente" and frente) or (r["papel"] == "aterro" and r["etapa"] <= et), .3, muro)     # noqa: B023
        if carga:
            _cargas(ax, caso, .3 * H)
        if caso["agua"] and (caso["agua"]["fim"] if agua else caso["agua"]["obra"]):
            _agua(ax, caso["agua"]["fim"] if agua else caso["agua"]["obra"])
        ax.set_xlim(-.5 * H, B + .9 * H)
        ax.set_ylim(-1.35 * H - c["dente"], caso["contorno"][3] + .15 * H)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(nome, fontsize=8)
    fig.tight_layout()
    return _salvar(fig, arq)


def contato(c, caso, fase, arq):
    """Tensão normal total nas interfaces, desenhada para fora do muro."""
    plt = EF.plt()
    fig, ax = plt.subplots(figsize=(7, 5.5))
    H = caso["H"]
    _regioes(ax, caso, lambda r: r["papel"] in ("muro", "dente"))
    todos = [v for r in fase["interfaces"] if r for v in r["tot"]]
    esc = .35 * H / max(max(todos), 1e-6)
    melhor = {}
    for s, r in zip(caso["interfaces"], fase["interfaces"]):
        if not r:
            continue
        L = math.dist(s["a"], s["b"])
        tx, ty = (s["b"][0] - s["a"][0]) / L, (s["b"][1] - s["a"][1]) / L
        P = sorted(zip(r["s"], r["tot"]))
        base = [(s["a"][0] + tx * q, s["a"][1] + ty * q) for q, _ in P]
        fora = [(x - ty * p * esc, y + tx * p * esc) for (x, y), (_, p) in zip(base, P)]
        cor = EF.VERDE if s["papel"] == "base" else EF.VERMELHO if s["papel"] == "tras" else EF.AZUL
        ax.fill(*zip(*(base + fora[::-1])), color=cor, alpha=.3, lw=0)
        ax.plot(*zip(*fora), color=cor, lw=1)
        k = max(range(len(P)), key=lambda i: P[i][1])
        if P[k][1] > melhor.get(s["papel"], (0,))[0]:
            melhor[s["papel"]] = (P[k][1], fora[k], base[k], cor)
    nomes = {"base": "base", "tras": "aterro", "frente": "solo na frente"}
    for papel, (p, f, (x, y), cor) in melhor.items():
        ax.plot([f[0]], [f[1]], "o", color=cor, ms=4, label=f"{nomes[papel]}: máximo de {br(p, 1)} kPa em y = {br(y)} m" if papel != "base"
                else f"base: máximo de {br(p, 1)} kPa em x = {br(x)} m")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.margins(.05)
    _legenda(ax, -.13, 2)
    return _salvar(fig, arq)


def deslocamentos(c, caso, fs, arq):
    """Deslocamento horizontal da parede em cada fase e recalque do terreno na última."""
    plt = EF.plt()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(8.5, 4.6))
    fs = [f for f in fs if f.get("muro")]
    for k, f in enumerate(fs):
        p = f["muro"]["perfil"]
        a1.plot([u * 1000 for _, u in p], [y for y, _ in p], color=EF.CORES[k % 10], label=f["nome"], lw=1.8 if f is fs[-1] else .9)
    p = max(fs[-1]["muro"]["perfil"], key=lambda q: abs(q[1]))
    _maximo(a1, p[1] * 1000, p[0], f"{br(p[1] * 1000, 1)} mm\ny = {br(p[0])} m", EF.VERMELHO)
    a1.set_xlabel("ux da parede (mm), negativo para a frente")
    a1.set_ylabel("y (m)")
    t = [q for q in fs[-1].get("terreno") or [] if q[0] < caso["B"] + 2.5 * caso["H"]]
    if t:
        a2.plot([x for x, _ in t], [u * 1000 for _, u in t], color=EF.AZUL, label=f"terreno, fase {fs[-1]['nome']}")
        q = min(t, key=lambda v: v[1])
        _maximo(a2, q[0], q[1] * 1000, f"{br(q[1] * 1000, 1)} mm\nx = {br(q[0])} m", EF.AZUL)
    a2.set_xlabel("x (m)")
    a2.set_ylabel("uy na superfície (mm)")
    for ax in (a1, a2):
        ax.grid(True)
        ax.margins(.12)
        _legenda(ax, -.15, 2)
    fig.tight_layout()
    return _salvar(fig, arq)


def msf(res, arq):
    plt = EF.plt()
    fig, ax = plt.subplots(figsize=(6, 4))
    k = 0
    for r in res:
        cm = r["res"].get("curva_msf")
        if cm:
            ax.plot(cm["u_mm"], cm["msf"], "o-", ms=3, color=EF.CORES[k], label=f"{r['modelo']}: ΣMsf = {br(r['res']['FS'], 3)}")
            k += 1
    if not k:
        EF.plt().close(fig)
        return None
    ax.set_xlabel("Deslocamento total do topo do muro (mm)")
    ax.set_ylabel("ΣMsf")
    ax.grid(True)
    _legenda(ax, -.16, 2)
    return _salvar(fig, arq)


def todas(c, caso, res, dest):
    f = {"modelo": modelo(c, caso, dest / "fig_modelo.png"), "fases": fases(c, caso, dest / "fig_fases.png")}
    for r in res:
        m, v, fs = r["modelo"], r["ver"], r["res"]["fases"]
        if v["fases"]:
            ult = next(x for x in fs if x["nome"] == v["fases"][-1]["fase"])
            f[f"contato_{m}"] = contato(c, caso, ult, dest / f"fig_contato_{m}.png")
            pior = max(v["fases"], key=lambda x: max(j["Md"] / j["M_Rd"] for j in x["juntas"]))
            f[f"esforcos_{m}"] = Q.esforcos(c, pior, dest / f"fig_esforcos_{m}.png")
        if any(x.get("muro") for x in fs):
            f[f"desloc_{m}"] = deslocamentos(c, caso, fs, dest / f"fig_desloc_{m}.png")
    if res:
        f["msf"] = msf(res, dest / "fig_msf.png")
    return f
