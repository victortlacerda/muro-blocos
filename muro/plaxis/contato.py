"""Esforços no muro a partir das tensões lidas nas interfaces.

As tensões de cada interface viram forças no contorno do corpo (parede, sapata e dente). Com elas e os pesos, o equilíbrio
de qualquer pedaço dá N, V e M na seção que o separa do resto: as juntas da parede, a ponta e o talão.

O contorno é percorrido com o corpo à direita. Para um trecho de tangente (tx, ty), a compressão p empurra o corpo na
direção (ty, −tx), e o cisalhamento, na direção s·(tx, ty). O sinal s do PLAXIS é o que fecha o equilíbrio do muro inteiro."""
from __future__ import annotations

import math

from shapely.geometry import Polygon, box


def forcas(caso, itf):
    """Forças elementares no contorno. itf[i] = {"s": [distância ao início do trecho], "tot", "ef", "tau"}, com compressão
    positiva, na ordem de caso["interfaces"] (None: interface sem resultado). Devolve [(i, x, y, p_total, p_efetivo, τ, dl)]."""
    out = []
    for i, (seg, r) in enumerate(zip(caso["interfaces"], itf)):
        if not r:
            continue
        L = math.dist(seg["a"], seg["b"])
        pts = sorted(zip(r["s"], r["tot"], r["ef"], r["tau"]))
        # completa até as pontas do trecho, com o valor do ponto vizinho
        pts = [(0.0, *pts[0][1:])] + pts + [(L, *pts[-1][1:])]
        for (s1, *v1), (s2, *v2) in zip(pts, pts[1:]):
            if s2 - s1 < 1e-9:
                continue
            n = 4                                              # subdivide, para o braço de alavanca variar dentro do trecho
            for k in range(n):
                f = (k + .5) / n
                s = s1 + (s2 - s1) * f
                v = [a + (b - a) * f for a, b in zip(v1, v2)]
                x, y = (seg["a"][j] + (seg["b"][j] - seg["a"][j]) * s / L for j in (0, 1))
                out.append((i, x, y, *v, (s2 - s1) / n))
    return out


class Contato:
    def __init__(self, caso, itf):
        self.caso = caso
        self.f0 = forcas(caso, itf)
        self.tan = [((s["b"][0] - s["a"][0]) / math.dist(s["a"], s["b"]), (s["b"][1] - s["a"][1]) / math.dist(s["a"], s["b"]))
                    for s in caso["interfaces"]]
        self.pesos = [(Polygon(p["pol"]), p["W"]) for p in caso["pesos"]]
        res = {}
        for s in (1, -1):
            F = self._vet(s)
            fx, fy = sum(q[3] for q in F), sum(q[4] for q in F) - sum(w for _, w in self.pesos)
            res[s] = (math.hypot(fx, fy), fx, fy)
        self.s = min(res, key=lambda k: res[k][0])
        self.F = self._vet(self.s)
        self.residuo, self.res_x, self.res_y = res[self.s]

    def _vet(self, s):
        """[(i, x, y, Fx, Fy)]"""
        out = []
        for i, x, y, p, _, tau, dl in self.f0:
            tx, ty = self.tan[i]
            out.append((i, x, y, (p * ty + s * tau * tx) * dl, (-p * tx + s * tau * ty) * dl))
        return out

    def papel(self, nome):
        return [q for q in self.F if self.caso["interfaces"][q[0]]["papel"] == nome]

    def peso(self, caixa):
        """(peso, x, y) do muro dentro da caixa (x1, y1, x2, y2)."""
        W = Wx = Wy = 0.0
        for pol, w in self.pesos:
            r = pol.intersection(box(*caixa))
            if r.area > 1e-12:
                k = w * r.area / pol.area
                W, Wx, Wy = W + k, Wx + k * r.centroid.x, Wy + k * r.centroid.y
        return W, (Wx / W if W else 0.0), (Wy / W if W else 0.0)

    def junta(self, z, t):
        """N (compressão), V (para a frente) e momentos no eixo da seção da parede, a z do topo: M do empuxo horizontal e
        dM das forças verticais, positivos quando tracionam a face do aterro."""
        c = self.caso
        xc, y0 = c["bp"] + t / 2, -z
        F = [q for q in self.F if q[2] > y0 and self.caso["interfaces"][q[0]]["papel"] != "base"
             and c["bp"] - 1e-6 <= q[1] <= c["bp"] + c["tb"] + 1e-6 and q[2] > -c["Hp"] + 1e-9]
        W, xw, _ = self.peso((-1e3, y0, 1e3, 1e3))
        return {"N": W - sum(q[4] for q in F), "V": -sum(q[3] for q in F), "M": sum(-q[3] * (q[2] - y0) for q in F),
                "dM": sum(q[4] * (q[1] - xc) for q in F) - W * (xw - xc)}

    def balanco(self, nome):
        """V e M na face da parede, na meia altura da sapata: ponta com tração embaixo, talão com tração em cima.
        O momento das forças horizontais (atrito na base, sobretudo) só entra quando aumenta o total. Quando alivia, fica de
        fora: ele vem junto com uma força normal na seção, e contar só o alívio seria contra a segurança."""
        c = self.caso
        yc = -(c["Hp"] + c["H"]) / 2
        if nome == "ponta":
            xs, dentro, cx = c["bp"], (lambda x: x < c["bp"] - 1e-9), (-1e3, -1e3, c["bp"], -c["Hp"])
        else:
            xs = c["bp"] + c["tb"]
            dentro, cx = (lambda x: x > xs + 1e-9), (xs, -1e3, 1e3, -c["Hp"])
        F = [q for q in self.F if dentro(q[1]) and q[2] <= -c["Hp"] + 1e-6]
        W, xw, _ = self.peso(cx)
        V = sum(q[4] for q in F) - W                             # positivo para cima
        Mh = sum(q[3] * (q[2] - yc) for q in F)
        if nome == "ponta":
            Mv = sum(q[4] * (xs - q[1]) for q in F) - W * (xs - xw)
        else:
            V, Mv = -V, sum(-q[4] * (q[1] - xs) for q in F) + W * (xw - xs)
        return {"V": V, "M": Mv + max(Mh, 0.0), "Mh": Mh}

    def base(self):
        """Resultantes na base: N', subpressão, excentricidade e força horizontal que desliza o muro."""
        c = self.caso
        hor = [q for q in self.f0 if c["interfaces"][q[0]]["material"] == "base"]
        N = sum(q[4] * q[6] for q in hor)
        U = sum((q[3] - q[4]) * q[6] for q in hor)
        x = sum(q[4] * q[6] * q[1] for q in hor) / N if N > 0 else math.nan
        E, P = -sum(q[3] for q in self.papel("tras")), sum(q[3] for q in self.papel("frente"))
        e = c["B"] / 2 - x
        larg = c["B"] - 2 * abs(e)
        return {"N": N, "U": U, "x": x, "e": e, "larg": larg, "E": E, "P": P, "H": E - P, "sigma": N / larg if N > 0 and larg > 0 else math.inf,
                "T_base": sum(q[3] for q in self.papel("base"))}
