"""Sólidos do muro (polígonos x–z, z para baixo a partir do topo), usados no croqui e na vista 3D.
x = 0 na ponta da sapata."""
from __future__ import annotations

from .cunha import y_terreno

CONCRETO, BLOCO, ACO = "#bfc3c9", "#d9897f", "#1566d1"
CORES_CAMADAS = ["#f3e9d2", "#e6d5b8", "#cdbb9a", "#c9d9a6", "#b8a682", "#a3926c", "#d8c3a5", "#bfa98a"]


def _faixa(pol, z1, z2):
    """Recorta o polígono à faixa z1 ≤ z ≤ z2."""
    def corta(pts, dentro, z0):
        out = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            if dentro(a):
                out.append(a)
            if dentro(a) != dentro(b):
                out.append((a[0] + (b[0] - a[0]) * (z0 - a[1]) / (b[1] - a[1]), z0))
        return out
    r = corta(pol, lambda q: q[1] >= z1 - 1e-9, z1)
    return corta(r, lambda q: q[1] <= z2 + 1e-9, z2) if r else r


def ret(x1, z1, x2, z2):
    return [(x1, z1), (x2, z1), (x2, z2), (x1, z2)]


def largura_fiada(c, k):
    """Largura da fiada k, contada de cima (0 = topo)."""
    return c["t2"] if c["n2"] and k >= c["n_fiadas"] - c["n2"] else c["t"]


def muro(c):
    """[(grupo, cor, polígono)] da sapata, do dente, do arranque e de cada fiada."""
    bp, B, Hp, H = c["bp"], c["B"], c["Hp"], c["H"]
    out = [("sapata", CONCRETO, ret(0, Hp, B, H))]
    if c["dente"]:
        x = B - c["x3"]
        out.append(("sapata", CONCRETO, ret(x - c["x2"], H, x, H + c["dente"])))
    if c["h"]:
        out.append(("sapata", CONCRETO, ret(bp, c["Hb"], bp + c["tb"], Hp)))
    for k in range(c["n_fiadas"]):
        out.append(("blocos", BLOCO, ret(bp, k * c["h_bloco"], bp + largura_fiada(c, k), (k + 1) * c["h_bloco"])))
    return out


def limites(c):
    """x e z do trecho desenhado: o terreno aparece até um pouco depois do último ponto da poligonal."""
    H, x0 = c["H"], c["bp"] + c["t"]
    ult = c["terreno"][-2][0] if len(c["terreno"]) > 2 else 0
    x2 = max(c["B"] + 0.7 * H, x0 + min(ult + 0.3 * H, 3 * H))
    fundo = H + c["dente"] + 0.35 * H
    xs = [0, x2 - x0] + [p[0] for p in c["terreno"] if 0 < p[0] < x2 - x0]
    topo = -max(y_terreno(c["terreno"], x) for x in xs)
    return -0.5 * H, x2, topo, fundo


def solo(c):
    """[(camada, cor, polígono)] atrás, embaixo e na frente do muro."""
    x1, x2, topo, fundo = limites(c)
    bp, B, Hp, H, x0 = c["bp"], c["B"], c["Hp"], c["H"], c["bp"] + c["t"]
    zt = c["Hb"] - (c["n2"] or 0) * c["h_bloco"]
    ter = [(x0 + x, -y) for x, y in c["terreno"] if x < x2 - x0] + [(x2, -y_terreno(c["terreno"], x2 - x0))]
    face = [(B, H), (B, Hp), (bp + c["tb"], Hp)] + ([(bp + c["tb"], zt), (x0, zt)] if c["n2"] else [])
    atras = ter + [(x2, H)] + face
    base = [(x1, H)]
    if c["dente"]:
        xd, zd = B - c["x3"], H + c["dente"]
        base += [(xd - c["x2"], H), (xd - c["x2"], zd), (xd, zd), (xd, H)]
    base += [(x2, H), (x2, fundo), (x1, fundo)]
    pols = [atras, base]
    D = c["D"] or 0
    if D:
        zf = H - D
        pols.append([(x1, zf), (0 if zf >= Hp else bp, zf)] + ([] if zf >= Hp else [(bp, Hp), (0, Hp)]) + [(0, H), (x1, H)])
    out = []
    for pol in pols:
        for i, cm in enumerate(c["camadas"]):
            z1 = topo - 1 if i == 0 else cm["z1"]
            z2 = fundo if i == len(c["camadas"]) - 1 else min(cm["z2"], fundo)
            r = _faixa(pol, z1, z2) if z2 > z1 else []
            if len(r) >= 3:
                out.append((cm["nome"], CORES_CAMADAS[i % len(CORES_CAMADAS)], r))
    return out


def barras(c):
    """Barras no corte: [(x1, z1, x2, z2)]."""
    bp, c_s, B, H, Hp = c["bp"], c["c_s"], c["B"], c["H"], c["Hp"]
    a = c["t"] - c["d_v"]
    zt = c["Hb"] - (c["n2"] or 0) * c["h_bloco"]
    out = [(bp + c["d_v"], 0.03, bp + c["d_v"], H - c_s if not c["n2"] else c["Hb"])]
    if c["n2"]:
        out.append((bp + c["t2"] - a, zt + 0.03, bp + c["t2"] - a, H - c_s))
    return out + [(c_s, H - c_s, B - c_s, H - c_s), (c_s, Hp + c_s, B - c_s, Hp + c_s)]


def vista3d(c):
    """Modelo da vista 3D: um trecho de muro. O aterro é mais curto que o muro, para a parede e as barras aparecerem."""
    W = max(1.2 * c["H"], 6 * c["s_v"])
    W1 = 0.55 * W                                       # até onde vai o aterro
    sol = [{"grupo": g, "cor": cor, "y": [0, W], "pts": p} for g, cor, p in muro(c)]
    bp, B, H, Hp = c["bp"], c["B"], c["H"], c["Hp"]
    for _, cor, p in solo(c):
        embaixo = min(z for _, z in p) >= H - 1e-6
        frente = max(x for x, _ in p) <= bp + 1e-6
        sol.append({"grupo": "solo", "cor": cor, "y": [0, W] if embaixo or frente else [0, W1], "pts": p})
    lin = []
    # juntas verticais dos blocos (amarração) na face da frente; o comprimento do bloco é só do desenho
    comp = 2 * c["h_bloco"]
    for k in range(c["n_fiadas"]):
        y = comp / 2 if k % 2 else comp
        while y < W - 1e-6:
            lin.append({"grupo": "blocos", "cor": "#7d4038", "a": [bp, y, k * c["h_bloco"]], "b": [bp, y, (k + 1) * c["h_bloco"]]})
            y += comp
    for x1, z1, x2, z2 in barras(c):
        passo = c["s_v"] if x1 == x2 else c["s_s"]
        y = passo / 2
        while y < W:
            lin.append({"grupo": "armadura", "cor": ACO, "a": [x1, y, z1], "b": [x2, y, z2], "frente": True})
            y += passo
    if c["q"]:
        x0, x2 = bp + c["t"], limites(c)[1]
        for i in range(6):
            x = x0 + (x2 - x0) * (i + .5) / 6
            z = -y_terreno(c["terreno"], x - x0)
            for j in range(4):
                y = W1 * (j + .5) / 4
                s = 0.12 * H
                lin += [{"grupo": "sobrecarga", "cor": "#333399", "a": [x, y, z - s], "b": [x, y, z]},
                        {"grupo": "sobrecarga", "cor": "#333399", "a": [x - s / 5, y, z - s / 3], "b": [x, y, z]},
                        {"grupo": "sobrecarga", "cor": "#333399", "a": [x + s / 5, y, z - s / 3], "b": [x, y, z]}]
    return {"solidos": sol, "linhas": lin, "largura": W}
