"""Empuxo com terreno qualquer atrás do muro: método da cunha (Coulomb), por equilíbrio de fatias verticais.

Terreno: poligonal [(x, y)], x a partir da face de trás do muro, y para cima a partir do topo do muro; depois do último
ponto o terreno segue horizontal. O plano do empuxo é vertical, em x0, e o empuxo age com inclinação δ (zero no terreno
horizontal; num terreno que sobe, a inclinação média do terreno em cima da cunha, como em Rankine). Para cada profundidade z do plano, a
superfície de ruptura é a reta que dá o maior empuxo. Por fatia, com forças horizontais entre as fatias:

    dE = [(dW + q·dx − u·dl·cosθ)·tan(θ − φ) − c·dl·cosφ/cos(θ − φ)] / [1 + tanδ·tan(θ − φ)]   (horizontal, solo)

Com terreno horizontal e uma camada, dá o empuxo de Rankine. O diagrama sai da derivada do empuxo: σ(z) = dE/dz, e
o momento na profundidade h é a integral de E(z) de 0 a h."""
from __future__ import annotations

import math

from .caso import GAMMA_W

N_FATIAS = 60


def y_terreno(pts, x):
    if x <= pts[0][0]:
        return pts[0][1]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if x <= x2:
            return y2 if x2 == x1 else y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return pts[-1][1]


def _phi(cm, tipo):
    """Repouso: cunha ativa sem coesão, que depois é multiplicada por K0/Ka (em perfil)."""
    return math.radians(cm["phi"]), cm["c"] if tipo == "ativo" else 0.0


def _razao(cm, tipo):
    """K0/Ka da camada, com K0 = 1 − sen φ e Ka de Rankine: 1 + sen φ."""
    return 1.0 if tipo == "ativo" else 1 + math.sin(math.radians(cm["phi"]))


def peso_coluna(c, y, z, total=False):
    """Peso da coluna de solo entre o terreno (cota y acima do topo) e a profundidade z. Acima do topo do muro o solo é
    o da primeira camada; se o terreno desce, a coluna começa na cota do terreno."""
    zw = c["zw"] if c["zw"] is not None else math.inf
    cams = c["camadas"]
    s = cams[0]["gamma"] * max(y + min(z, 0.0), 0.0) if y > 0 else 0.0
    ini = max(-y, 0.0)
    for i, cm in enumerate(cams):
        a, b = max(cm["z1"], ini), min(cm["z2"] if i < len(cams) - 1 else math.inf, z)
        if b <= a:
            continue
        seco = max(min(b, max(zw, a)) - a, 0.0)
        s += cm["gamma"] * seco + (cm["gamma_sat"] - (0 if total else GAMMA_W)) * (b - a - seco)
    return s


def _cam(c, z):
    for cm in c["camadas"]:
        if z < cm["z2"]:
            return cm
    return c["camadas"][-1]


def _saida(pts, x0, z, th):
    """Vértices do terreno a partir de x0 e a abscissa em que a reta de ruptura sai nele."""
    t = math.tan(th)
    # onde a reta sai no terreno (num degrau, ela sai pela face vertical)
    fim = [(x0, y_terreno(pts, x0))] + [p for p in pts if p[0] > x0]
    f = lambda p: p[1] + z - (p[0] - x0) * t      # noqa: E731
    xf = None
    for p1, p2 in zip(fim, fim[1:]):
        if f(p2) <= 0:
            xf = p1[0] + (p2[0] - p1[0]) * f(p1) / (f(p1) - f(p2))
            break
    if xf is None:
        xf = fim[-1][0] + f(fim[-1]) / t
    return [p[0] for p in fim], xf


def _E(c, pts, x0, z, th, tipo, td=0.0):
    """Empuxo efetivo horizontal da cunha com a reta em θ a partir do ponto (x0, z); td = tan δ."""
    t = math.tan(th)
    xs, xf = _saida(pts, x0, z, th)
    cortes = sorted({x0, xf} | {x for x in xs if x0 < x < xf}
                    | {x0 + (z - cm["z2"]) / t for cm in c["camadas"] if 0 < (z - cm["z2"]) / t < xf - x0})
    E = 0.0
    for a, b in zip(cortes, cortes[1:]):
        n = max(1, round(N_FATIAS * (b - a) / (xf - x0)))
        dx = (b - a) / n
        for i in range(n):
            x = a + (i + .5) * dx
            zb = z - (x - x0) * t
            cm = _cam(c, zb)
            ph, co = _phi(cm, tipo)
            dW = (peso_coluna(c, y_terreno(pts, x), zb) + c["q"]) * dx
            E += ((dW * math.tan(th - ph) - co * dx / math.cos(th) * math.cos(ph) / math.cos(th - ph))
                  / (1 + td * math.tan(th - ph)))
    return E


def empuxo_max(c, pts, x0, z, tipo, td=0.0):
    """Maior empuxo entre as retas de ruptura (busca em grade e refino)."""
    if z + y_terreno(pts, x0) <= 1e-9:
        return 0.0, None
    a, b = math.radians(3), math.radians(89)
    melhor, th = -math.inf, None
    for n in (44, 10, 10):
        d = (b - a) / n
        vs = [(_E(c, pts, x0, z, a + i * d, tipo, td), a + i * d) for i in range(n + 1)]
        m = max(vs)
        if m[0] > melhor:
            melhor, th = m
        a, b = max(m[1] - d, math.radians(3)), min(m[1] + d, math.radians(89))
    return melhor, th


def inclinacao(c, x0, h):
    """tan δ do empuxo ativo no plano x0: inclinação do terreno entre o plano e a saída da cunha crítica."""
    pts, td = c["terreno"], 0.0
    lim = math.tan(math.radians(min(cm["phi"] for cm in c["camadas"] if cm["z1"] < h)))
    for _ in range(4):
        th = empuxo_max(c, pts, x0, h, "ativo", td)[1]
        if th is None:
            return 0.0
        xf = _saida(pts, x0, h, th)[1]
        novo = min(max((y_terreno(pts, xf) - y_terreno(pts, x0)) / (xf - x0), 0.0), lim)
        if abs(novo - td) < 1e-3:
            return novo
        td = novo
    return td


def plano_talao(c, x0, z):
    """Empuxo pelo plano inclinado do talão (o modelo do GEO5). A terra entre esse plano, para o lado do muro, e o plano
    vertical x0 desce junto com a cunha, com atrito φ' e coesão c' no plano. Do equilíbrio dela sai tan δ no plano vertical:
        V = [E + c·l·cosφ/cos(a − φ)]/tan(a − φ),    E·tan δ = V − We
    a: ângulo do plano com a horizontal, procurado para dar o maior E (o menor δ); We: peso dessa terra, com a sobrecarga.
    Devolve também a distância xe de We até x0, tan a e a altura h do plano. Com terreno horizontal, a = 45° + φ/2, δ = 0
    e V = We; com talude contínuo, dá Rankine."""
    cm = _cam(c, z - 1e-6)
    ph, co = _phi(cm, "ativo")
    tab = [-0.95 + i * (math.tan(ph) + 0.95) / 24 for i in range(25)]
    Es = [max(empuxo_max(c, c["terreno"], x0, z, "ativo", t)[0], 1e-9) for t in tab]      # E(tan δ), a mesma para todos os planos

    def E(td):
        k = min(max(int((td - tab[0]) / (tab[1] - tab[0])), 0), 23)
        f = (td - tab[k]) / (tab[1] - tab[0])
        return Es[k] * (Es[k + 1] / Es[k]) ** f
    a0, a1 = ph + 0.15, math.pi / 2 - 0.03
    pior = None
    for n in (24, 10):
        d = (a1 - a0) / n
        for i in range(n + 1):
            p = _plano(c, x0, z, a0 + i * d, ph, co, E, tab)
            if pior is None or p["td"] < pior["td"]:
                pior = p
        a0, a1 = pior["a"] - d, pior["a"] + d
    return pior


def _plano(c, x0, z, a, ph, co, E, tab, n=200):
    pts, ta = c["terreno"], math.tan(a)
    We = Mw = sf = 0.0
    h = z + max(y_terreno(pts, x0 - i * z / ta / 50) for i in range(51))
    dx = h / ta / n
    for i in range(n):
        s = (i + .5) * dx
        zb, y = z - s * ta, y_terreno(pts, x0 - s)
        if zb + y > 0:
            w = (peso_coluna(c, y, zb) + c["q"]) * dx
            We, Mw, sf = We + w, Mw + w * s, s + dx / 2
    k = co * sf / math.cos(a) * math.cos(ph) / math.cos(a - ph)
    V = lambda td: (E(td) + k) / math.tan(a - ph)             # noqa: E731
    lo, hi = tab[0], tab[-1]
    for _ in range(30):
        td = (lo + hi) / 2
        if E(td) * td - V(td) + We > 0:
            hi = td
        else:
            lo = td
    return {"a": a, "td": td, "V": V(td), "We": We, "xe": Mw / We if We else 0.0, "ta": ta, "h": sf * ta}


def perfil(c, x0, h, tipo, n=40, td=0.0):
    """E(z), do terreno no plano x0 até a profundidade h: devolve F, M em h e o diagrama por trechos."""
    z0 = -y_terreno(c["terreno"], x0)
    zs = [z0 + (h - z0) * i / n for i in range(n + 1)]
    Es, th = [], None
    for z in zs:
        e, t = empuxo_max(c, c["terreno"], x0, z, tipo, td)
        Es.append(e)
        th = t or th
    # sem tração: onde a coesão daria σ < 0, o empuxo é zero
    dif = [max(b - a, 0.0) * _razao(_cam(c, (zs[i] + zs[i + 1]) / 2), tipo) for i, (a, b) in enumerate(zip(Es, Es[1:]))]
    Es = [0.0]
    for d in dif:
        Es.append(Es[-1] + d)
    M = sum((Es[i] + Es[i + 1]) / 2 * (zs[i + 1] - zs[i]) for i in range(n))
    diag = [(zs[i], (Es[i + 1] - Es[i]) / (zs[i + 1] - zs[i]), zs[i + 1], (Es[i + 1] - Es[i]) / (zs[i + 1] - zs[i])) for i in range(n)]
    return {"F": Es[-1], "M": M, "diag": diag, "theta": math.degrees(th) if th else None, "td": td}
