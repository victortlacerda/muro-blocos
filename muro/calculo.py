"""Cálculo manual do muro de blocos com sapata de concreto, por metro de muro.

Empuxo no plano vertical que passa pela extremidade do talão (Rankine: terreno horizontal, sem atrito no plano).
A terra sobre o talão conta como peso do muro. Profundidades z a partir do topo do muro."""
from __future__ import annotations

import math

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


def esforcos_empuxo(c, h):
    """Solo (com sobrecarga) e água até a profundidade h: força (kN/m) e momento em h (kN·m/m)."""
    F, M = _soma(diagrama(c, h), h)
    hw = max(h - _zw(c), 0.0)
    Fw = GAMMA_W * hw ** 2 / 2
    return {"F_solo": F, "M_solo": M, "F_agua": Fw, "M_agua": Fw * hw / 3, "F": F + Fw, "M": M + Fw * hw / 3}


def estabilidade(c):
    H, B, Hp = c["H"], c["B"], c["Hp"]
    e = esforcos_empuxo(c, H)
    pesos = [("Parede", c["gamma_muro"] * c["t"] * Hp, c["bp"] + c["t"] / 2),
             ("Sapata", c["gamma_muro"] * B * c["hs"], B / 2)]
    W_solo = sigma_v(c, Hp, q=0.0, total=True) * c["bt"]
    if c["bt"] > 0:
        pesos.append(("Terra sobre o talão", W_solo, B - c["bt"] / 2))
    U = GAMMA_W * max(H - _zw(c), 0.0) * B / 2 if c["subpressao"] == "sim" else 0.0
    M_U = U * 2 * B / 3                       # triangular, máxima no talão
    Pf = Mf = 0.0
    if c["frente"] != "nenhuma":
        cm = camada(c, H, True)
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
    H_res = N * math.tan(math.radians(c["psi"])) + c["a"] * B + Pf
    r = {"empuxo": e, "pesos": pesos, "U": U, "M_U": M_U, "Pf": Pf, "Mf": Mf, "N": N, "M_res": M_res, "M_tomb": M_tomb,
         "FS_tomb": M_res / M_tomb if M_tomb else math.inf, "H_res": H_res,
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


def resistencia_flexao(c, N):
    """M_Rd da junta (EN 1996-1-1, 6.6): alvenaria 3,5‰, aço 10‰, N de compressão (kN/m) no eixo da parede."""
    fd, fyd = c["fk"] * 1000 / c["gamma_M"], c["fyk"] * 1000 / c["gamma_s"]
    As = math.pi * (c["phi_v"] / 1000) ** 2 / 4 / c["s_v"]
    d, t, Es = c["d_v"], c["t"], c["Es"] * 1e6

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


def juntas(c):
    """Verificação de cada junta horizontal, da 1 (sapata-primeira fiada) até a do topo."""
    out = []
    for j in range(1, c["n_fiadas"] + 1):
        h = c["Hb"] - (j - 1) * c["h_bloco"]
        e = esforcos_empuxo(c, h)
        N = c["gamma_muro"] * c["t"] * h
        esb = h / c["t"]
        if esb > 27:
            raise ValueError(f"Esbeltez h/t = {esb:.1f} maior que 27: a EN 1996-1-1 não permite. Aumente o bloco.")
        # console: comprimento de flambagem de 2h
        M2 = N * (2 * h) ** 2 / (2000 * c["t"]) if esb > 12 else 0.0
        Md, Vd = c["gamma_f"] * e["M"] + M2, c["gamma_f"] * e["F"]
        r = resistencia_flexao(c, N)
        rho = r["As"] / c["d_v"]
        fvd = min(0.35 + 17.5 * rho, 0.7) * 1000 / c["gamma_M"]
        VRd = fvd * c["d_v"]
        out.append({"j": j, "h": h, "N": N, "M": e["M"], "V": e["F"], "esbeltez": esb, "M2": M2, "Md": Md, "Vd": Vd,
                    "rho": rho, "fvd": fvd, "V_Rd": VRd, **r, "ok_M": Md <= r["M_Rd"], "ok_V": Vd <= VRd})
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


def arranque(c):
    """Pé do trecho de concreto (h > 0), com as mesmas barras da parede."""
    if c["h"] <= 0:
        return None
    e = esforcos_empuxo(c, c["Hp"])
    As = math.pi * (c["phi_v"] / 1000) ** 2 / 4 / c["s_v"]
    return {"M": e["M"], "V": e["F"],
            **concreto(c, c["t"], c["d_v"], As, c["gamma_f"] * e["M"], c["gamma_f"] * e["F"], "Arranque de concreto")}


def sapata(c, est):
    """Ponta (tração embaixo) e talão (tração em cima) como balanços, concreto pela NBR 6118. A reação do solo é a
    linear; U já está descontada em N, então a pressão da água na base é somada de volta."""
    B, d, h = c["B"], c["d_s"], c["hs"]
    As = math.pi * (c["phi_s"] / 1000) ** 2 / 4 / c["s_s"]
    peso = c["gamma_muro"] * h
    u = lambda x: 2 * est["U"] / B * x / B                       # noqa: E731
    terra = sigma_v(c, c["Hp"], q=0.0, total=True)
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
                V, M = _integra(lambda s: tens(L - s) - peso, L)
            else:
                V, M = _integra(lambda s: terra + peso + cb["Q"] / L - tens(B - L + s), L)
            if pior is None or M > pior[1]:
                pior = (V, M, cb["nome"])
        V, M = max(pior[0], 0.0), max(pior[1], 0.0)
        out[nome] = {"L": L, "V": V, "M": M, "caso": pior[2], **concreto(
            c, h, d, As, c["gamma_f"] * M, c["gamma_f"] * V, f"Sapata ({NOMES[nome]})")}
    return out


NOMES = {"ponta": "ponta", "talao": "talão"}


def calcular(c):
    e = estabilidade(c)
    r = {"est": e, "diagrama": diagrama(c, c["H"]), "juntas": juntas(c), "arranque": arranque(c), "sapata": sapata(c, e)}
    v = [("Tombamento", e["FS_tomb"], c["FS_tomb"], "min", e["ok_tomb"]),
         ("Deslizamento na base", e["FS_desl"], c["FS_desl"], "min", e["ok_desl"]),
         ("Excentricidade na base e/B", e["e_rel"], c["e_max"], "max", e["ok_e"])]
    if e["ok_base"] is not None:
        v.append(("Capacidade de carga da base", e["FS_base"], c["FS_base"], "min", e["ok_base"]))
    m = max(r["juntas"], key=lambda j: j["Md"] / j["M_Rd"])
    s = max(r["juntas"], key=lambda j: j["Vd"] / j["V_Rd"])
    v += [(f"Flexocompressão da parede (junta {m['j']}), M_d/M_Rd", m["Md"] / m["M_Rd"], 1.0, "max", m["ok_M"]),
          (f"Cisalhamento da parede (junta {s['j']}), V_d/V_Rd", s["Vd"] / s["V_Rd"], 1.0, "max", s["ok_V"])]
    partes = [(f"da sapata ({NOMES[k]})", p) for k, p in r["sapata"].items()]
    if r["arranque"]:
        partes.insert(0, ("do arranque de concreto", r["arranque"]))
    for n, p in partes:
        v += [(f"Armadura {n}, A_s,nec/A_s", p["As_nec"] / p["As"], 1.0, "max", p["ok_M"]),
              (f"Cisalhamento {n}, V_d/V_Rd1", p["Vd"] / p["V_Rd"], 1.0, "max", p["ok_V"])]
    r["quadro"] = [dict(zip(("nome", "valor", "limite", "tipo", "ok"), x)) for x in v]
    r["ok"] = all(x["ok"] for x in r["quadro"])
    return r
