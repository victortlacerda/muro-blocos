"""Cálculo manual do muro de blocos com sapata de concreto, por metro de muro.

Empuxo no plano vertical que passa pela extremidade do talão (Rankine: terreno horizontal, sem atrito no plano).
A terra sobre o talão conta como peso do muro. Profundidades z a partir do topo do muro."""
from __future__ import annotations

import math

from . import cunha, retas
from .caso import GAMMA_W


def coef(cm, tipo):
    s = math.sin(math.radians(cm["phi"]))
    return {"ativo": (1 - s) / (1 + s), "repouso": 1 - s, "passivo": (1 + s) / (1 - s)}[tipo]


def camada(c, z, acima=True):
    """Camada na profundidade z; em cima de uma divisa, a de cima (acima=True) ou a de baixo."""
    for cm in c["camadas"]:
        if z < cm["z2"] - 1e-9 or (acima and z <= cm["z2"] + 1e-9):
            return cm
    return c["camadas"][-1]


def _zw(c):
    return c["zw"] if c["zw"] is not None else math.inf


def sigma_v(c, z, q=None, total=False):
    """σ'v (ou a tensão total) na profundidade z, com a sobrecarga."""
    s, zw = c["q"] if q is None else q, _zw(c)
    for cm in c["camadas"]:
        a, b = cm["z1"], min(cm["z2"], z)
        if b <= a:
            break
        seco = max(min(b, zw) - a, 0.0)
        s += cm["gamma"] * seco + (cm["gamma_sat"] - (0 if total else GAMMA_W)) * (b - a - seco)
    return s


def empuxo(c, z, acima=True, q=None):
    cm, sv = camada(c, z, acima), sigma_v(c, z, q)
    K = coef(cm, c["empuxo"])
    if c["empuxo"] == "repouso":
        return K * sv
    return max(K * sv - 2 * cm["c"] * math.sqrt(K), 0.0)


def _cortes(c, h):
    zs = {0.0, h} | {cm["z2"] for cm in c["camadas"] if cm["z2"] < h - 1e-9}
    if _zw(c) < h - 1e-9:
        zs.add(_zw(c))
    zs = sorted(zs)
    for a, b in list(zip(zs, zs[1:])):       # onde a tração da coesão termina (σ'a = 0)
        cm = camada(c, a, False)
        if c["empuxo"] == "ativo" and cm["c"] > 0:
            K = coef(cm, "ativo")
            f = lambda z: K * sigma_v(c, z) - 2 * cm["c"] * math.sqrt(K)   # noqa: E731
            if f(a) < 0 < f(b):
                zs.append(a + (b - a) * -f(a) / (f(b) - f(a)))
    return sorted(zs)


def diagrama(c, h):
    """Trechos lineares (z1, σ1, z2, σ2) do empuxo do solo até a profundidade h."""
    zs = _cortes(c, h)
    return [(a, empuxo(c, a, False), b, empuxo(c, b, True)) for a, b in zip(zs, zs[1:])]


def _soma(trechos, h):
    """Força e momento em relação à profundidade h."""
    F = M = 0.0
    for a, s1, b, s2 in trechos:
        L = b - a
        F += (s1 + s2) / 2 * L
        M += s1 * L * (h - a - L / 2) + (s2 - s1) * L / 2 * (h - a - 2 * L / 3)
    return F, M


class Empuxo:
    """Empuxo no plano vertical em x0 (medido da face de trás do topo do muro) até a profundidade hmax. Terreno
    horizontal: Rankine exato. Outros terrenos: método da cunha (cunha.py)."""

    def __init__(self, c, x0, hmax, inclinado=False):
        """inclinado: empuxo ativo no talão, com tan δ = td (o menor entre a inclinação média do terreno e o que resulta
        do plano inclinado do talão ao muro). vert: (componente vertical, posição a partir de x0); braco: fator do momento."""
        self.c, self.p, self.td, self.vert, self.braco = c, None, 0.0, None, 1.0
        if not c["plano"]:
            ce = {**c, "terreno": c["terreno_empuxo"]}
            desce = any(b[1] < a[1] - 1e-9 for a, b in zip(ce["terreno"], ce["terreno"][1:]))
            if inclinado and c["empuxo"] == "ativo":
                self.td = cunha.inclinacao(ce, x0, hmax)
                pl = cunha.plano_talao(ce, x0, hmax)
                if pl["td"] < self.td:
                    self.td = pl["td"]
                    if self.td < 0:                  # a tensão cresce desde a saída do plano inclinado, mais acima
                        self.braco = max(pl["h"] / (hmax + cunha.y_terreno(ce["terreno"], x0)), 1.0)
                else:
                    pl = None
                self.p = cunha.perfil(ce, x0, hmax, "ativo", td=self.td)
                e = self.ate(hmax)
                Fv = self.td * e["F_solo"]
                # momento, em relação a x0, da força no plano inclinado menos o do peso de terra já contado
                self.vert = (Fv, (pl["We"] * pl["xe"] - pl["V"] * e["M_solo"] / self.braco / max(e["F_solo"], 1e-9) / pl["ta"]) if pl else 0.0)
                return
            self.p = cunha.perfil(ce, x0, hmax, c["empuxo"])
            if desce and c["q"]:
                # terreno que desce: na parede, a sobrecarga não é aliviada (vale o maior dos dois empuxos)
                com_q = self.p
                self.p = cunha.perfil({**ce, "q": 0.0}, x0, hmax, c["empuxo"])
                dq = lambda a, b: c["q"] * coef(camada(c, (a + b) / 2), c["empuxo"])      # noqa: E731
                self.p["diag"] = [(a, s + dq(a, b), b, t + dq(a, b)) for a, s, b, t in self.p["diag"]]
                if _soma(com_q["diag"], hmax)[0] > _soma(self.p["diag"], hmax)[0]:
                    self.p = com_q

    def ate(self, h):
        if self.p is None:
            return esforcos_empuxo(self.c, h)
        tr = [(a, s1, min(b, h), s2) for a, s1, b, s2 in self.p["diag"] if a < h - 1e-9]
        F, M = _soma(tr, h)
        return _com_agua(self.c, h, F, M * self.braco)

    def diagrama(self, h):
        return diagrama(self.c, h) if self.p is None else self.p["diag"]


def _empuxo_em(c, x0, hmax, inclinado=False):
    """Empuxo no plano x0. Se a entrada traz c["memo"] (um dicionário), o mesmo plano não é calculado de novo."""
    memo = c.get("memo")
    if memo is None:
        return Empuxo(c, x0, hmax, inclinado)
    k = (round(x0, 6), round(hmax, 6), inclinado, c["empuxo"])
    if k not in memo:
        memo[k] = Empuxo(c, x0, hmax, inclinado)
    return memo[k]


def esforcos_empuxo(c, h):
    """Solo (com sobrecarga) e água até a profundidade h, com terreno horizontal: força (kN/m) e momento em h."""
    return _com_agua(c, h, *_soma(diagrama(c, h), h))


def _com_agua(c, h, F, M):
    hw = max(h - _zw(c), 0.0)
    Fw = GAMMA_W * hw ** 2 / 2
    return {"F_solo": F, "M_solo": M, "F_agua": Fw, "M_agua": Fw * hw / 3, "F": F + Fw, "M": M + Fw * hw / 3}


def x_tras(c, z):
    """Distância entre a face de trás do topo do muro e a da parede na profundidade z."""
    return c["t2"] - c["t"] if c["n2"] and z > c["Hb"] - c["n2"] * c["h_bloco"] + 1e-9 else 0.0


def terra(c, x1, x2, base=None, n=200):
    """Peso de terra (total) entre x1 e x2, do terreno até a profundidade base (ou até a parede ou a sapata).
    Devolve (peso, x do centro)."""
    P = Px = 0.0
    if x2 - x1 < 1e-9:
        return 0.0, x1
    for i in range(n):
        x = x1 + (i + .5) * (x2 - x1) / n
        w = cunha.peso_coluna(c, cunha.y_terreno(c["terreno"], x), base or c["Hp"], total=True) * (x2 - x1) / n
        P += w
        Px += w * x
    return P, Px / P if P else x1


def pesos_muro(c):
    """(nome, peso, x a partir da ponta da sapata)."""
    g, bp, B = c["gamma_muro"], c["bp"], c["B"]
    zt = c["Hb"] - (c["n2"] or 0) * c["h_bloco"]             # onde a parede engrossa
    if c["n2"]:
        out = [("Parede, trecho de cima", g * c["t"] * zt, bp + c["t"] / 2),
               ("Parede, trecho de baixo", g * c["t2"] * (c["Hp"] - zt), bp + c["t2"] / 2)]
    else:
        out = [("Parede", g * c["t"] * c["Hp"], bp + c["t"] / 2)]
    out.append(("Sapata", g * B * c["hs"], B / 2))
    if c["dente"]:
        out.append(("Dente da sapata", g * c["x2"] * c["dente"], B - c["x3"] - c["x2"] / 2))
    x0 = bp + c["t"]
    if c["n2"]:
        w, x = terra(c, 0.0, c["t2"] - c["t"], zt)
        out.append(("Terra sobre o degrau da parede", w, x0 + x))
    if c["bt"] > 0:
        a = c["tb"] - c["t"]
        w, x = terra(c, a, a + c["bt"])
        out.append(("Terra sobre o talão", w, x0 + x))
    return out


def estabilidade(c):
    """Terreno quebrado, com talão e empuxo ativo: dois métodos, a cunha (cunha.py) e as retas do terreno (retas.py, o do
    GEO5). Vale o que der a menor folga no deslizamento e no tombamento, os dois em relação ao mínimo exigido."""
    if c["plano"] or c["bt"] <= 0 or c["empuxo"] != "ativo":
        return _estabilidade(c, "cunha")
    rs = [_estabilidade(c, m) for m in ("cunha", "retas")]
    folga = lambda r: min(r["FS_desl"] / c["FS_desl"], r["FS_tomb"] / c["FS_tomb"])      # noqa: E731
    r = min(rs, key=folga)
    o = rs[1] if r is rs[0] else rs[0]
    r["outro"] = {k: o[k] for k in ("metodo", "FS_desl", "FS_tomb")} | {"E": o["empuxo"]["F"], "N": o["N"]}
    return r


def _estabilidade(c, metodo):
    H, B = c["H"], c["B"]
    if metodo == "retas":
        t = retas.talao(c, c["terreno_empuxo"])
        e, diag, theta = _com_agua(c, H, t["F"], t["M"]), t["diag"], t["plano"]
        Fv, Mv = t["Fv"], t["Mv"]
        delta = math.degrees(math.atan(Fv / t["F"])) if t["F"] else 0.0
    else:
        emp = _empuxo_em(c, B - c["bp"] - c["t"], H, c["bt"] > 0)
        e, diag, theta = emp.ate(H), emp.diagrama(H), emp.p["theta"] if emp.p else None
        (Fv, Mv), delta = emp.vert or (0.0, 0.0), math.degrees(math.atan(emp.td))
    pesos = pesos_muro(c)
    if abs(Fv) > 0.005:
        pesos.append(("Componente vertical do empuxo", Fv, B + Mv / Fv))
    U = GAMMA_W * max(H - _zw(c), 0.0) * B / 2 if c["subpressao"] == "sim" else 0.0
    M_U = U * 2 * B / 3                       # triangular, máxima no talão
    Pf = Mf = 0.0
    if c["frente"] != "nenhuma":
        cm = camada(c, H - c["D"] / 2)
        K = coef(cm, c["frente"])
        s0 = 2 * cm["c"] * math.sqrt(K) if c["frente"] == "passivo" else 0.0
        Pf = K * cm["gamma"] * c["D"] ** 2 / 2 + s0 * c["D"]
        Mf = K * cm["gamma"] * c["D"] ** 3 / 6 + s0 * c["D"] ** 2 / 2
    N = sum(p[1] for p in pesos) - U
    if N <= 0:
        raise ValueError("A subpressão é maior que o peso: o muro flutua. Aumente a sapata ou rebaixe a água.")
    M_res = sum(p[1] * p[2] for p in pesos) + Mf
    M_tomb = e["M"] + M_U
    # sobrecarga sobre o talão: ajuda a estabilidade, por isso só entra na tensão da base (o pior dos dois casos)
    casos = []
    for nome, Q in (("sem a sobrecarga sobre o talão", 0.0), ("com a sobrecarga sobre o talão", c["q"] * c["bt"])):
        Nc = N + Q
        x = (M_res - M_tomb + Q * (B - c["bt"] / 2)) / Nc
        exc = B / 2 - x
        larg = B - 2 * abs(exc)
        casos.append({"nome": nome, "N": Nc, "x": x, "e": exc, "larg": larg,
                      "sigma": Nc / larg if larg > 0 else math.inf, "Q": Q})
        if not Q and c["q"] * c["bt"] == 0:
            break
    pior = max(casos, key=lambda k: k["sigma"])
    e_rel = max(abs(k["e"]) for k in casos) / B
    H_res = N * math.tan(math.radians(c["psi"])) + c["a"] * max(casos[0]["larg"], 0.0) + Pf        # adesão só na largura B − 2|e|, como o GEO5
    r = {"empuxo": e, "metodo": metodo, "diagrama": diag, "theta": theta, "pesos": pesos, "Fv": Fv, "delta": delta, "U": U, "M_U": M_U, "Pf": Pf, "Mf": Mf, "N": N, "M_res": M_res, "M_tomb": M_tomb,
         "FS_tomb": M_res / M_tomb if M_tomb else math.inf, "H_res": H_res, "larg_desl": max(casos[0]["larg"], 0.0),
         "FS_desl": H_res / e["F"] if e["F"] else math.inf, "casos_base": casos, "base": pior, "e_rel": e_rel,
         "FS_base": c["R"] / pior["sigma"] if c["R"] else None}
    r["ok_tomb"] = r["FS_tomb"] >= c["FS_tomb"]
    r["ok_desl"] = r["FS_desl"] >= c["FS_desl"]
    r["ok_e"] = e_rel <= c["e_max"]
    r["ok_base"] = None if r["FS_base"] is None else r["FS_base"] >= c["FS_base"]
    return r


def _bloco(eps):
    """Diagrama parábola-retângulo: coeficiente de área e posição da resultante, com a deformação na borda (‰)."""
    if eps <= 2:
        return eps * (6 - eps) / 12, (8 - eps) / (4 * (6 - eps))
    return (3 * eps - 2) / (3 * eps), (eps * (3 * eps - 4) + 2) / (2 * eps * (3 * eps - 2))


def resistencia_flexao(c, N, t=None):
    """M_Rd da junta (EN 1996-1-1, 6.6): alvenaria 3,5‰, aço 10‰, N de compressão (kN/m) no eixo da parede."""
    fd, fyd = c["fk"] * 1000 / c["gamma_M"], c["fyk"] * 1000 / c["gamma_s"]
    As = math.pi * (c["phi_v"] / 1000) ** 2 / 4 / c["s_v"]
    t, Es = t or c["t"], c["Es"] * 1e6
    d = t - (c["t"] - c["d_v"])                      # a barra acompanha a face do aterro

    def estado(x):
        em = min(3.5, 10 * x / (d - x)) if x < d else 3.5
        es = em * (d - x) / x
        al, be = _bloco(em)
        C = al * fd * x
        ss = max(min(es / 1000 * Es, fyd), -fyd)
        return C, be, ss, em, es
    a, b = 1e-6, t
    if estado(b)[0] - As * estado(b)[2] < N:
        raise ValueError("Compressão alta demais na parede: toda a seção comprimida. Aumente o bloco ou f_k.")
    for _ in range(80):
        x = (a + b) / 2
        C, _, ss, *_ = estado(x)
        a, b = (x, b) if C - As * ss < N else (a, x)
    C, be, ss, em, es = estado(x)
    return {"M_Rd": C * (t / 2 - be * x) + As * ss * (d - t / 2), "x": x, "As": As, "fd": fd, "fyd": fyd, "eps_m": em,
            "eps_s": es, "sigma_s": ss, "C": C, "beta": be}


def _acoes_parede(c, emps, h, t):
    """N, M (no eixo da seção) e V da parede na profundidade h, em que ela tem a largura t."""
    zt = c["Hb"] - (c["n2"] or 0) * c["h_bloco"]
    e = emps[t > c["t"]].ate(h)
    g = c["gamma_muro"]
    if t == c["t"]:
        return g * t * h, e["M"], e["F"], 0.0
    Wc, Wt = g * c["t"] * zt, terra(c, 0.0, t - c["t"], zt)[0]
    # o trecho de cima fica para a frente do eixo e a terra do degrau, para trás
    dM = Wc * (t - c["t"]) / 2 - Wt * c["t"] / 2
    return Wc + Wt + g * t * (h - zt), e["M"], e["F"], dM


def _empuxos_parede(c):
    if c["empuxo_parede"] == "repouso":
        c = {**c, "empuxo": "repouso"}
    return {False: _empuxo_em(c, 0.0, c["Hp"]), True: _empuxo_em(c, c["t2"] - c["t"], c["Hp"]) if c["n2"] else None}


def verificar_junta(c, j, h, t, N, M, V, dM):
    """Flexocompressão e cisalhamento da junta j, a h do topo, com largura t. M vem do empuxo e dM das cargas verticais."""
    esb = h / t
    if esb > 27:
        raise ValueError(f"Esbeltez h/t = {esb:.1f} maior que 27: a EN 1996-1-1 não permite. Aumente o bloco.")
    # console: comprimento de flambagem de 2h
    M2 = N * (2 * h) ** 2 / (2000 * t) if esb > 12 else 0.0
    # o alívio do peso (dM < 0) não é majorado
    Md, Vd = max(c["gamma_f"] * M + (c["gamma_f"] if dM > 0 else 1) * dM, 0.0) + M2, c["gamma_f"] * V
    r = resistencia_flexao(c, N, t)
    d = t - (c["t"] - c["d_v"])
    rho = r["As"] / d
    fvd = min(c["fvk"] + 17.5 * rho, 0.7) * 1000 / c["gamma_M"]
    return {"j": j, "h": h, "t": t, "d": d, "N": N, "M": M, "dM": dM, "V": V, "esbeltez": esb, "M2": M2, "Md": Md,
            "Vd": Vd, "rho": rho, "fvd": fvd, "V_Rd": fvd * d, **r, "ok_M": Md <= r["M_Rd"], "ok_V": Vd <= fvd * d}


def juntas(c, emps):
    """Verificação de cada junta horizontal, da 1 (concreto-primeira fiada) até a do topo."""
    out = []
    for j in range(1, c["n_fiadas"] + 1):
        h = round(c["Hb"] - (j - 1) * c["h_bloco"], 6)
        t = c["t2"] if c["n2"] and j <= c["n2"] else c["t"]
        out.append(verificar_junta(c, j, h, t, *_acoes_parede(c, emps, h, t)))
    return out


def _tensao_linear(N, exc, B, x):
    """Tensão no solo a x da ponta: trapézio (|e| ≤ B/6) ou triângulo, sem tração."""
    if abs(exc) <= B / 6:
        s1, s2 = N / B * (1 + 6 * exc / B), N / B * (1 - 6 * exc / B)
        return s1 + (s2 - s1) * x / B
    L = 3 * (B / 2 - abs(exc))
    y = x if exc > 0 else B - x
    return max(2 * N / L * (1 - y / L), 0.0)


def _integra(f, L, n=400):
    """Força e momento de f(s) num balanço de comprimento L, em relação ao engaste (s = distância ao engaste)."""
    ds = L / n
    F = M = 0.0
    for i in range(n):
        s = (i + .5) * ds
        F += f(s) * ds
        M += f(s) * s * ds
    return F, M


def concreto(c, h, d, As, Md, Vd, onde):
    """Seção de concreto sem estribos, flexão simples (NBR 6118, 17.2, 17.3.5.2.1 e 19.4.1), por metro."""
    fcd, fyd = c["fck"] * 1000 / c["gamma_c"], c["fyk"] * 1000 / c["gamma_s"]
    fctm = 0.3 * c["fck"] ** (2 / 3) if c["fck"] <= 50 else 2.12 * math.log(1 + 0.11 * c["fck"])
    fctd = 0.7 * fctm * 1000 / c["gamma_c"]

    def As_nec(m):
        k = 1 - 2 * m / (0.85 * fcd * d ** 2)
        if k < 0:
            raise ValueError(f"{onde}: a altura é pequena para o momento. Aumente a seção.")
        x = d * (1 - math.sqrt(k)) / 0.8
        return m / (fyd * (d - 0.4 * x)), x
    M_min = 0.8 * h ** 2 / 6 * 1.3 * fctm * 1000
    a_calc, x = As_nec(Md)
    a_min = max(As_nec(M_min)[0], 0.0015 * h)
    xr = As * fyd / (0.8 * 0.85 * fcd)
    k, rho = max(1.6 - d, 1.0), min(As / d, 0.02)
    VRd = 0.25 * fctd * k * (1.2 + 40 * rho) * d
    return {"h": h, "d": d, "Md": Md, "Vd": Vd, "x": x, "As": As, "As_calc": a_calc, "As_min": a_min, "M_min": M_min,
            "As_nec": max(a_calc, a_min), "M_Rd": As * fyd * (d - 0.4 * xr), "V_Rd": VRd, "k": k, "rho": rho, "x_rd": xr,
            "fcd": fcd, "fyd": fyd, "fctd": fctd, "ok_M": As >= max(a_calc, a_min) - 1e-12 and xr / d <= 0.45,
            "ok_V": Vd <= VRd}


def arranque(c, emps):
    """Pé do trecho de concreto (h > 0), com as mesmas barras da parede."""
    if c["h"] <= 0:
        return None
    t = c["tb"]
    _, M, V, dM = _acoes_parede(c, emps, c["Hp"], t)
    As = math.pi * (c["phi_v"] / 1000) ** 2 / 4 / c["s_v"]
    Md = max(c["gamma_f"] * M + (c["gamma_f"] if dM > 0 else 1) * dM, 0.0)
    return {"M": M, "dM": dM, "V": V, **concreto(c, t, t - (c["t"] - c["d_v"]), As, Md, c["gamma_f"] * V, "Arranque de concreto")}


def sapata(c, est):
    """Ponta (tração embaixo) e talão (tração em cima) como balanços, concreto pela NBR 6118. A reação do solo é a
    linear; U já está descontada em N, então a pressão da água na base é somada de volta. Com a resultante do lado do
    talão, a ponta fica com a tensão média, sem o alívio: o empuxo pode crescer do ativo para o de repouso, usado na parede. O
    peso próprio da ponta alivia e não é descontado. As duas regras são as do GEO5. V e M são os maiores entre os casos de carga."""
    B, d, h = c["B"], c["d_s"], c["hs"]
    As = math.pi * (c["phi_s"] / 1000) ** 2 / 4 / c["s_s"]
    peso = c["gamma_muro"] * h
    u = lambda x: 2 * est["U"] / B * x / B                       # noqa: E731
    xt = c["tb"] - c["t"]
    W = lambda s: cunha.peso_coluna(c, cunha.y_terreno(c["terreno"], xt + s), c["Hp"], total=True)    # noqa: E731
    out = {}
    for nome, L in (("ponta", c["bp"]), ("talao", c["bt"])):
        if L <= 0:
            continue
        pior = None
        for cb in est["casos_base"]:
            if abs(cb["e"]) >= B / 2:
                raise ValueError("A resultante cai fora da base: o muro tomba. Aumente a sapata.")
            tens = lambda x: _tensao_linear(cb["N"], cb["e"], B, x) + u(x)     # noqa: E731, B023
            if nome == "ponta":
                p = tens if cb["e"] >= 0 else lambda x: cb["N"] / B + u(x)          # noqa: E731, B023
                V, M = _integra(lambda s: p(L - s), L)
            else:
                V, M = _integra(lambda s: W(s) + peso + cb["Q"] / L - tens(B - L + s), L)
                V, M = V + max(est["Fv"], 0.0), M + max(est["Fv"], 0.0) * L          # componente vertical do empuxo, na ponta do talão
            pior = (V, M, cb["nome"]) if pior is None else (max(V, pior[0]), *max((M, cb["nome"]), pior[1:], key=lambda k: k[0]))
        V, M = max(pior[0], 0.0), max(pior[1], 0.0)
        out[nome] = {"L": L, "V": V, "M": M, "caso": pior[2], **concreto(
            c, h, d, As, c["gamma_f"] * M, c["gamma_f"] * V, f"Sapata ({NOMES[nome]})")}
    return out


NOMES = {"ponta": "ponta", "talao": "talão"}


def calcular(c):
    e = estabilidade(c)
    emps = _empuxos_parede(c)
    r = {"est": e, "diagrama": e["diagrama"], "juntas": juntas(c, emps), "arranque": arranque(c, emps), "sapata": sapata(c, e)}
    v = [("Tombamento", e["FS_tomb"], c["FS_tomb"], "min", e["ok_tomb"]),
         ("Deslizamento na base", e["FS_desl"], c["FS_desl"], "min", e["ok_desl"]),
         ("Excentricidade na base e/B", e["e_rel"], c["e_max"], "max", e["ok_e"])]
    if e["ok_base"] is not None:
        v.append(("Capacidade de carga da base", e["FS_base"], c["FS_base"], "min", e["ok_base"]))
    m = max(r["juntas"], key=lambda j: j["Md"] / j["M_Rd"])
    s = max(r["juntas"], key=lambda j: j["Vd"] / j["V_Rd"])
    v += [(f"Flexocompressão da parede (junta {m['j']}), Md/MRd", m["Md"] / m["M_Rd"], 1.0, "max", m["ok_M"]),
          (f"Cisalhamento da parede (junta {s['j']}), Vd/VRd", s["Vd"] / s["V_Rd"], 1.0, "max", s["ok_V"])]
    partes = [(f"da sapata ({NOMES[k]})", p) for k, p in r["sapata"].items()]
    if r["arranque"]:
        partes.insert(0, ("do arranque de concreto", r["arranque"]))
    for n, p in partes:
        v += [(f"Armadura {n}, As,nec/As", p["As_nec"] / p["As"], 1.0, "max", p["ok_M"]),
              (f"Cisalhamento {n}, Vd/VRd1", p["Vd"] / p["V_Rd"], 1.0, "max", p["ok_V"])]
    r["quadro"] = [dict(zip(("nome", "valor", "limite", "tipo", "ok"), x)) for x in v]
    r["ok"] = all(x["ok"] for x in r["quadro"])
    return r
