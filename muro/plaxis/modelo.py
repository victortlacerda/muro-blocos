"""Monta, calcula e salva o muro de blocos no PLAXIS 2D.

Coordenadas do modelo: x = 0 na ponta da sapata, y = 0 no topo do muro, y para cima.
Modelagem: parede, arranque, sapata e dente são volumes Linear elastic, Non-porous. Interfaces em todo o contato com o solo,
com Material mode Custom: atrás e na frente, o material da camada (com o Rinter dela); embaixo da sapata, um material com o
atrito e a adesão da base. Fases: K0 procedure com o terreno na cota da base (superfície e camadas horizontais), muro, solo
na frente, aterro em camadas, sobrecarga, nível d'água e Safety.

O contorno do muro é percorrido num sentido só (topo, face de trás, talão, base, ponta, face da frente), sempre com o corpo do
muro à direita. Assim, as tensões das interfaces têm um único sinal de cisalhamento a descobrir (contato.py)."""
from __future__ import annotations

import json
import math
import os
import time

from .. import geometria as G
from ..cunha import y_terreno
from .api import ErroPlaxis, _parentes, achar, ativar, definir, nome_de, opcional, tentar, valor
from .entrada import MALHAS

R6 = 6


def _p(x, y):
    return (round(x, R6), round(y, R6))


def _divide(a, b, passo):
    """Cotas entre a e b (a < b) em partes iguais de no máximo `passo`."""
    n = max(1, math.ceil((b - a) / passo - 1e-9))
    return [round(a + (b - a) * k / n, R6) for k in range(1, n + 1)]


def terreno_modelo(c, xmax):
    """Terreno atrás do muro em coordenadas do modelo, da face da parede até xmax."""
    x0 = c["bp"] + c["t"]
    pts = [_p(x0 + x, y) for x, y in c["terreno"] if x0 + x < xmax - 1e-6]
    return pts + [_p(xmax, y_terreno(c["terreno"], xmax - x0))]


def montar_caso(c, modelo_solo, ident):
    """Tudo o que o PLAXIS precisa, só com números: regiões, interfaces, fases, cargas e água."""
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    H, B, Hp, bp, tb = c["H"], c["B"], c["Hp"], c["bp"], c["tb"]
    xmin, xmax, ymin = _p(-c["cont_lat"] * H, 0)[0], _p(B + c["cont_lat"] * H, 0)[0], _p(0, -H - c["cont_fundo"] * H)[1]
    ter = terreno_modelo(c, xmax)
    ytop = max(0.0, max(y for _, y in ter))
    if ymin >= -(H + c["dente"]) - 1e-9:
        raise ValueError("Profundidade do contorno: o modelo tem de descer abaixo do dente da sapata")

    # camadas em cotas do modelo: a primeira sobe até o ponto mais alto, a última desce até o contorno
    cams = [{"chave": f"C{i}", "y1": -cm["z1"], "y2": -cm["z2"], **{k: cm[k] for k in (
        "nome", "gamma", "gamma_sat", "phi", "c", "psi", "E", "nu", "Rinter")}} for i, cm in enumerate(c["camadas"], 1)]
    cams = [m for m in cams if m["y1"] > ymin + 1e-6]
    cams[0]["y1"], cams[-1]["y2"] = max(ytop, cams[0]["y1"]), ymin

    # corpo do muro
    corpo, conc, alv = [], [], []
    for grupo, _, pol in G.muro(c):
        P = Polygon([(x, -z) for x, z in pol])
        (conc if grupo == "sapata" else alv).append(P)
    dente = None
    if c["dente"]:
        dente = conc.pop(1)                                 # na fase inicial ainda é solo
    zt = c["Hb"] - (c["n2"] or 0) * c["h_bloco"]
    trechos = [box(bp, -zt, bp + c["t"], 0)] + ([box(bp, -c["Hb"], bp + c["t2"], -zt)] if c["n2"] else [])
    for P in trechos:
        corpo.append({"material": "alvenaria", "pol": P})
    for P in conc:
        corpo.append({"material": "concreto", "pol": P})
    muro = unary_union([r["pol"] for r in corpo])

    regs = []

    def junta(pol, papel, **k):
        for g in getattr(pol, "geoms", [pol]):
            if g.geom_type == "Polygon" and g.area > 1e-6:
                regs.append({"pts": [_p(*q) for q in g.exterior.coords[:-1]], "papel": papel, **k})

    def por_camada(area, papel, **k):
        for m in cams:
            junta(area.intersection(box(xmin - 1, m["y2"], xmax + 1, m["y1"])), papel, material=m["chave"], **k)
    fund = box(xmin, ymin, xmax, -H)
    por_camada(fund.difference(dente) if dente else fund, "fundacao")
    if dente:
        por_camada(dente, "dente")
    for r in corpo:
        junta(r["pol"], "muro", material=r["material"])
    if c["D"]:
        frente = box(xmin, -H, bp, -(H - c["D"])).difference(muro)
        por_camada(frente, "frente")

    # aterro: camadas de no máximo dz_aterro, separadas também nas divisas entre solos e no topo da sapata
    fixas = sorted({-H, _p(0, -Hp)[1], _p(0, ytop)[1]} | {_p(0, m["y1"])[1] for m in cams if -H < m["y1"] < ytop})
    niveis = [_p(0, -H)[1]]
    for a, b in zip(fixas, fixas[1:]):
        niveis += _divide(a, b, c["dz_aterro"])
    tras = Polygon(ter + [_p(xmax, -H), _p(bp + c["t"], -H)]).difference(muro)
    for k, (a, b) in enumerate(zip(niveis, niveis[1:])):
        m = next(m for m in cams if m["y2"] <= (a + b) / 2 <= m["y1"])
        junta(tras.intersection(box(0, a, xmax, b)), "aterro", material=m["chave"], etapa=k)
    n_et = len(niveis) - 1

    # interfaces, no sentido do contorno. O material de "base" é o do atrito base-solo
    cam_em = lambda y: next(m["chave"] for m in cams if m["y2"] - 1e-9 <= y <= m["y1"] + 1e-9)      # noqa: E731
    itf = []

    def interface(a, b, papel, base=False, cortes=()):
        """Segmento a-b, dividido nas cotas `cortes` quando é vertical."""
        ys = [a[1], b[1]]
        if a[0] == b[0]:
            ys = sorted({a[1], b[1]} | {q for q in cortes if min(ys) + 1e-6 < q < max(ys) - 1e-6}, reverse=a[1] > b[1])
        pts = [(a[0], y) for y in ys] if a[0] == b[0] else [a, b]
        for p, q in zip(pts, pts[1:]):
            if math.dist(p, q) < 1e-6:
                continue
            ym = (p[1] + q[1]) / 2
            et = None
            if papel == "tras":
                et = next(k for k in range(n_et) if ym <= niveis[k + 1] + 1e-9)
                if p[1] == q[1]:                              # trecho horizontal: a camada que se apoia nele
                    et = next((k for k in range(n_et) if niveis[k + 1] > ym + 1e-6), n_et - 1)
            itf.append({"a": _p(*p), "b": _p(*q), "papel": papel, "etapa": et,
                        "material": "base" if base else cam_em(ym if p[0] == q[0] else ym + (1e-3 if papel != "base" else -1e-3))})
    divisas = [m["y1"] for m in cams]
    x0, y0 = bp + c["t"], ter[0][1]
    face = [(x0, y0)]
    if c["n2"]:
        face += [(x0, -zt), (bp + tb, -zt)]
    face += [(bp + tb, -Hp), (B, -Hp), (B, -H)]
    if c["n2"] and y0 < -zt:
        face = [(bp + tb, y0)] + face[3:]
    for a, b in zip(face, face[1:]):
        interface(_p(*a), _p(*b), "tras", cortes=niveis)
    base = [(B, -H)]
    if c["dente"]:
        xd, yd = B - c["x3"], -(H + c["dente"])
        base += [(xd, -H), (xd, yd), (xd - c["x2"], yd), (xd - c["x2"], -H)]
    base.append((0.0, -H))
    for a, b in zip(base, base[1:]):
        a, b = _p(*a), _p(*b)
        if a != b:
            interface(a, b, "base", base=a[1] == b[1], cortes=divisas)
    if c["D"]:
        yf = -(H - c["D"])
        fr = [(0.0, -H), (0.0, min(yf, -Hp))]
        if yf > -Hp:
            fr += [(bp, -Hp), (bp, yf)]
        for a, b in zip(fr, fr[1:]):
            if a != b:
                interface(_p(*a), _p(*b), "frente", cortes=divisas)

    # face vertical de um degrau do terreno: apoio horizontal, no lugar da outra parede
    apoios = []
    for a, b in zip(ter, ter[1:]):
        if abs(a[0] - b[0]) < 1e-9:
            y1, y2 = sorted((a[1], b[1]))
            ys = [y1] + [y for y in niveis if y1 + 1e-6 < y < y2 - 1e-6] + [y2]
            for p, q in zip(ys, ys[1:]):
                apoios.append({"a": (a[0], p), "b": (a[0], q), "etapa": next(k for k in range(n_et) if q <= niveis[k + 1] + 1e-9)})

    # sobrecarga por metro de projeção horizontal: num trecho inclinado, q·cos β por metro de linha. A linha é partida nos
    # vértices dos solos: uma linha que só passa perto de um vértice arredondado fica fora da malha, e o PLAXIS a ignora
    cargas = []
    if c["q"]:
        vert = {p for r in regs if r["papel"] == "aterro" for p in r["pts"]}
        for a, b in zip(ter, ter[1:]):
            if b[0] - a[0] > 1e-6:
                L, qy = math.dist(a, b), -c["q"] * (b[0] - a[0]) / math.dist(a, b)
                meio = sorted(p for p in vert if a[0] + 1e-6 < p[0] < b[0] - 1e-6
                              and abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / L < 1e-5)
                cargas += [{"a": p, "b": q, "qy": qy} for p, q in zip([a] + meio, meio + [b])]

    # água: durante a obra, no nível da frente ou na base, o que for mais fundo; no fim, os dois níveis informados
    na = None
    if c["zw"] is not None:
        obra = max(c["zwf"], H)
        fim = [_p(xmin, -c["zwf"]), _p(0, -c["zwf"]), _p(x0, -c["zw"]), _p(xmax, -c["zw"])]
        na = {"obra": [_p(xmin, -obra), _p(xmax, -obra)] if -obra > ymin else None, "fim": fim if -c["zw"] > ymin else None}
        if na["fim"] is None or min(y for _, y in fim) <= ymin:
            raise ValueError("Nível d'água: fica abaixo do modelo. Aumente a profundidade do contorno ou deixe o nível vazio")
        na["sobe"] = c["zw"] < H - 1e-9 or c["zwf"] < obra - 1e-9
    pesos = [{"x": r["pol"].centroid.x, "pol": [_p(*q) for q in r["pol"].exterior.coords[:-1]], "W": c["gamma_muro"] * r["pol"].area}
             for r in corpo] + ([{"x": dente.centroid.x, "pol": [_p(*q) for q in dente.exterior.coords[:-1]],
                                  "W": c["gamma_muro"] * dente.area}] if dente else [])
    return {"id": ident, "modelo_solo": modelo_solo, "contorno": (xmin, ymin, xmax, _p(0, ytop)[1]), "terreno": ter, "camadas": cams,
            "regioes": regs, "interfaces": itf, "apoios": apoios, "cargas": cargas, "agua": na, "niveis": niveis, "pesos": pesos,
            "muro": {"gamma": c["gamma_muro"], "E_alv": c["E_alv"] * 1e6, "nu_alv": c["nu_alv"], "E_conc": c["E_conc"] * 1e6,
                     "nu_conc": c["nu_conc"]},
            "base": {"phi": c["psi"], "c": c["a"], "camada": cam_em(-H - 1e-3)}, "c_min": c["c_min"], "malha": MALHAS[c["malha"]],
            "malha_nome": c["malha"], "max_passos": c["max_passos"], "passos_safety": c["passos_safety"],
            "H": H, "B": B, "Hp": Hp, "Hb": c["Hb"], "bp": bp, "tb": tb, "t": c["t"], "D": c["D"], "topo_solo_frente": -(H - c["D"]),
            "HS": {k: c[k] for k in ("hs_fator_Eoed", "hs_fator_Eur", "hs_m", "hs_pref", "hs_nu_ur")}}


def fases_previstas(caso):
    """[(nome, explicação)] das fases, na ordem do cálculo."""
    n_et = len(caso["niveis"]) - 1
    out = [("Initial phase", "K0 procedure, com o terreno na cota da base da sapata")]
    lista = [("muro", "sapata, parede e interface da base")]
    if caso["D"]:
        lista.append(("solo_frente", "solo na frente do muro"))
    lista += [(f"aterro_{k + 1}", f"camada de aterro até a cota {caso['niveis'][k + 1]:.2f} m".replace(".", ",")) for k in range(n_et)]
    if caso["cargas"]:
        lista.append(("sobrecarga", "sobrecarga no terreno"))
    if caso["agua"] and caso["agua"]["sobe"]:
        lista.append(("agua", "nível d'água final"))
    out += [(f"F{i:02d}_{n}", t) for i, (n, t) in enumerate(lista, 1)]
    return out + [(f"F{len(lista) + 1:02d}_safety", "Safety: redução de c' e tan φ'")]


class MuroPlaxis:
    def __init__(self, s_i, g_i):
        self.s_i, self.g_i = s_i, g_i
        self.log, self.nomes, self.sem_arco = [], {}, []

    # ------------------------------------------------------------ materiais
    def _solo(self, m, caso, ident=None, phi=None, coesao=None, psi=None, rinter=None):
        g, log = self.g_i, self.log
        hs = caso["modelo_solo"] == "HS" and ident is None      # o material da interface da base é sempre Mohr-Coulomb
        mat = g.soilmat()
        definir(log, mat, "Identification", ident or f"{m['chave']}_{caso['modelo_solo']}")
        tentar(log, "SoilModel", lambda: mat.setproperties("SoilModel", 3 if hs else 2),
               lambda: mat.setproperties("SoilModel", "Hardening Soil" if hs else "Mohr-Coulomb"))
        definir(log, mat, "DrainageType", "Drained")
        definir(log, mat, "gammaUnsat", m["gamma"])
        definir(log, mat, "gammaSat", m["gamma_sat"])
        E = m["E"] * 1000
        if hs:
            h = caso["HS"]
            definir(log, mat, "E50ref", E, ("E50Ref",))
            definir(log, mat, "EOedRef", E * h["hs_fator_Eoed"], ("EoedRef", "Eoedref"))
            definir(log, mat, "EURRef", E * h["hs_fator_Eur"], ("EurRef", "Eurref"))
            definir(log, mat, "PowerM", h["hs_m"], ("powerm", "m"))
            definir(log, mat, "nuUR", h["hs_nu_ur"], ("nu_ur", "NuUR"))
            definir(log, mat, "pRef", h["hs_pref"], ("Pref", "pref"))
        else:
            definir(log, mat, "ERef", E, ("Eref",))
            definir(log, mat, "nu", m["nu"])
        definir(log, mat, "cRef", max(m["c"] if coesao is None else coesao, caso["c_min"]), ("cref",))
        definir(log, mat, "phi", m["phi"] if phi is None else phi)
        definir(log, mat, "psi", m["psi"] if psi is None else psi)
        r = m["Rinter"] if rinter is None else rinter
        if r < 1:
            tentar(log, "Rinter manual", lambda: mat.setproperties("InterfaceStrengthMethod", "Manual"),
                   lambda: mat.setproperties("InterfaceStrengthDetermination", "Manual"),
                   lambda: mat.setproperties("InterfaceStrength", "Manual"))
            definir(log, mat, "Rinter", r)
        return mat

    def _elastico(self, ident, E, nu, gamma):
        g, log = self.g_i, self.log
        mat = g.soilmat()
        definir(log, mat, "Identification", ident)
        tentar(log, "SoilModel LE", lambda: mat.setproperties("SoilModel", 1), lambda: mat.setproperties("SoilModel", "Linear Elastic"))
        definir(log, mat, "DrainageType", "Non-porous", ("Drainagetype",))
        definir(log, mat, "gammaUnsat", gamma)
        definir(log, mat, "ERef", E, ("Eref",))
        definir(log, mat, "nu", nu)
        return mat

    # ------------------------------------------------------------ geometria, malha e fases
    def construir(self, caso):
        g, log = self.g_i, self.log
        self.s_i.new()
        tentar(log, "plane strain / 15 nós",
               lambda: g.setproperties("ModelType", "Plane strain", "ElementType", "15-Noded"),
               lambda: (setattr(g.Project, "ModelType", "Plane strain"), setattr(g.Project, "ElementType", "15-Noded")))
        tentar(log, "unidades", lambda: g.setproperties("UnitForce", "kN", "UnitLength", "m", "UnitTime", "day", "WaterWeight", 10.0))
        opcional(log, "título", lambda: g.setproperties("Title", caso["id"]))
        g.SoilContour.initializerectangular(*caso["contorno"])
        por_chave = {m["chave"]: m for m in caso["camadas"]}
        mats = {k: self._solo(m, caso) for k, m in por_chave.items()}
        w = caso["muro"]
        mats["alvenaria"] = self._elastico("Alvenaria", w["E_alv"], w["nu_alv"], w["gamma"])
        mats["concreto"] = self._elastico("Concreto", w["E_conc"], w["nu_conc"], w["gamma"])
        b = caso["base"]
        mats["base"] = self._solo(por_chave[b["camada"]], caso, "Interface_base", b["phi"], b["c"], 0.0, 1.0)

        g.gotostructures()
        solos = {"fundacao": [], "dente": [], "muro": [], "frente": [], "aterro": {}}
        for r in caso["regioes"]:
            solo = achar(g.polygon(*r["pts"]), "Soil")
            tentar(log, "material do cluster", lambda s=solo, n=r["material"]: s.setproperties("Material", mats[n]),
                   lambda s=solo, n=r["material"]: g.setmaterial(s, mats[n]))
            (solos["aterro"].setdefault(r["etapa"], []) if r["papel"] == "aterro" else solos[r["papel"]]).append(solo)
        itfs = []
        for i in caso["interfaces"]:
            o = achar(g.posinterface(i["a"], i["b"]), "Interface")
            tentar(log, "interface Custom", lambda o=o: o.setproperties("MaterialMode", "Custom"), lambda o=o: setattr(o, "MaterialMode", "Custom"))
            tentar(log, "material da interface", lambda o=o, n=i["material"]: o.setproperties("Material", mats[n]),
                   lambda o=o, n=i["material"]: g.setmaterial(o, mats[n]))
            itfs.append(o)
        cargas = []
        for q in caso["cargas"]:
            o = achar(g.lineload(q["a"], q["b"]), "LineLoad")
            definir(log, o, "qy_start", q["qy"], ("qy_start_ref", "qy"))
            cargas.append(o)
        apoios = []
        for a in caso["apoios"]:
            o = achar(tentar(log, "line displacement", lambda a=a: g.linedispl(a["a"], a["b"]), lambda a=a: g.linedisplacement(a["a"], a["b"])), "Displ")
            definir(log, o, "Displacement_x", "Fixed")
            definir(log, o, "Displacement_y", "Free")
            apoios.append(o)
        self.nomes["interfaces"] = [nome_de(o) for o in itfs]

        na = {}
        if caso["agua"]:
            g.gotoflow()
            for k in ("obra", "fim"):
                if caso["agua"][k]:
                    wl = g.waterlevel(*caso["agua"][k])
                    na[k] = wl[0] if isinstance(wl, (list, tuple)) else wl

        g.gotomesh()
        tentar(log, "gerar malha", lambda: g.mesh(caso["malha"]))

        g.gotostages()
        fi = g.InitialPhase
        definir(log, fi, "DeformCalcType", "K0 procedure", ("CalculationType",))
        for s in solos["fundacao"] + solos["dente"]:        # os clusters criados por script nascem inativos
            ativar(log, g, s, fi, "fundação")

        def nivel(chave, fase):
            if chave in na:
                tentar(log, f"NA {chave}", lambda: g.setglobalwaterlevel(na[chave], fase),
                       lambda: g.Water.GlobalWaterLevel.__setitem__(fase, na[chave]))
        nivel("obra", fi)
        self.fases, prev = [], fases_previstas(caso)[1:]

        def nova(anterior, reset=False):
            ident = prev[len(self.fases)][0]
            f = g.phase(anterior)
            definir(log, f, "Identification", ident)
            opcional(log, "passos", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
            opcional(log, "Max steps", lambda: f.Deform.setproperties("MaxSteps", caso["max_passos"]))
            if reset:
                tentar(log, "zerar deslocamentos", lambda: f.Deform.setproperties("ResetDisplacementsToZero", True))
            self.fases.append((ident, f))
            return f

        def interfaces(papel, fase, etapa=None):
            for o, i in zip(itfs, caso["interfaces"]):
                if i["papel"] == papel and i["etapa"] == etapa:
                    ativar(log, g, o, fase, f"interface {papel}")
        f = nova(fi)
        for s in solos["muro"]:
            ativar(log, g, s, f, "muro")
        for s in solos["dente"]:
            tentar(log, "dente vira concreto", lambda s=s: g.setmaterial(s, f, mats["concreto"]),
                   lambda s=s: g.setmaterial(getattr(g, nome_de(s)), f, mats["concreto"]),        # o cluster do Staged construction
                   lambda s=s: [g.setmaterial(o, f, mats["concreto"]) for o in _parentes(g, nome_de(s))] or 1 / 0)
        interfaces("base", f)
        if caso["D"]:
            f = nova(f)
            for s in solos["frente"]:
                ativar(log, g, s, f, "solo na frente")
            interfaces("frente", f)
        for k in range(len(caso["niveis"]) - 1):
            f = nova(f)
            for s in solos["aterro"].get(k, []):
                ativar(log, g, s, f, f"aterro {k + 1}")
            interfaces("tras", f, k)
            for o, a in zip(apoios, caso["apoios"]):
                if a["etapa"] == k:
                    ativar(log, g, o, f, "apoio do degrau")
        if cargas:
            f = nova(f)
            for o in cargas:
                ativar(log, g, o, f, "sobrecarga")
        if caso["agua"] and caso["agua"]["sobe"]:
            f = nova(f)
            nivel("fim", f)
        fs = nova(f, reset=True)
        definir(log, fs, "DeformCalcType", "Safety", ("CalculationType",))
        # trocar o tipo de cálculo devolve os parâmetros ao padrão: os passos entram depois
        n = caso["passos_safety"]
        opcional(log, "passos", lambda: fs.Deform.setproperties("UseDefaultIterationParams", False))
        tentar(log, "Max steps da Safety", lambda: fs.Deform.setproperties("MaxSteps", n))
        opcional(log, "passos guardados na Safety", lambda: fs.setproperties("MaxStepsStored", n), lambda: setattr(fs, "MaxStepsStored", n))
        self.nomes["fases"] = [i for i, _ in self.fases]

    def calcular(self):
        t0 = time.time()
        tentar(self.log, "calcular", lambda: self.g_i.calculate())
        # LogInfo 103: o avanço da carga parou sem o solo desabar. O manual de referência (7.8.2) manda desligar o Arc-length control
        for k, (ident, f) in enumerate(self.fases[:-1]):
            if str(valor(f.LogInfo)) == "103":
                tentar(self.log, "Arc-length control", lambda: f.Deform.setproperties("ArcLengthControl", "Off"),      # noqa: B023
                       lambda: setattr(f.Deform, "ArcLengthControl", "Off"))                                          # noqa: B023
                self.sem_arco.append(ident)
                for _, g in self.fases[k:]:
                    g.ShouldCalculate = True
                tentar(self.log, "recalcular", lambda: self.g_i.calculate())
        res = []
        for ident, f in [("Initial phase", self.g_i.InitialPhase)] + self.fases:
            r = {"fase": ident, "resultado": str(valor(getattr(f, "CalculationResult", None)))}
            try:
                r["LogInfo"] = str(valor(f.LogInfo))
            except Exception:  # noqa: BLE001
                pass
            if ident.endswith("safety"):
                r["SumMsf"] = opcional(self.log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            res.append(r)
        return res, round(time.time() - t0, 1)


def rodar_caso(s_i, g_i, caso, pasta_resultados):
    pasta = os.path.join(pasta_resultados, caso["id"])
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p2dx"))
    m = MuroPlaxis(s_i, g_i)
    info = {"id": caso["id"], "caso": caso, "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        m.construir(caso)
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["fases_calc"], info["t_calc_s"] = m.calcular()
        tentar(m.log, "salvar resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["FS"] = next((r["SumMsf"] for r in reversed(info["fases_calc"]) if r.get("SumMsf")), None)
        ruins = [r for r in info["fases_calc"] if r["resultado"] not in ("1", "OK", "True") or r.get("LogInfo") not in (None, "0", "None")]
        info["ok"] = not ruins
        if ruins:
            r0 = ruins[0]
            info["erro"] = f"a fase {r0['fase']} não calculou até o fim (resultado {r0['resultado']}, LogInfo {r0.get('LogInfo')})." + (
                " O solo desaba nessa fase: confira taludes mais íngremes que φ', a coesão mínima e a sapata." if r0.get("LogInfo") == "111" else "")
    except (ErroPlaxis, Exception) as e:  # noqa: BLE001, B014
        info["ok"], info["erro"] = False, f"{type(e).__name__}: {e}"[:2000]
    info["nomes"], info["log_api"], info["sem_arco"] = m.nomes, m.log, m.sem_arco
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info
