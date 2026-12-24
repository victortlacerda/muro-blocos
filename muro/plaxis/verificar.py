"""Verificações do muro com os resultados do PLAXIS: base, parede, arranque e sapata, em cada fase com o aterro completo."""
from __future__ import annotations

import math

from .. import calculo as K
from .contato import Contato


def barra(fi, s):
    return math.pi * (fi / 1000) ** 2 / 4 / s


def verificar_fase(c, caso, fase):
    """fase: um item de resultados["fases"], com as interfaces lidas."""
    ct = Contato(caso, fase["interfaces"])
    b = ct.base()
    if not b["N"] > 0 or b["larg"] <= 0:
        raise ValueError("a resultante cai fora da base da sapata")
    Rh = b["N"] * math.tan(math.radians(c["psi"])) + c["a"] * b["larg"]
    b.update(R_h=Rh, FS_desl=Rh / b["H"] if b["H"] > 0 else math.inf, e_rel=abs(b["e"]) / c["B"],
             FS_base=c["R"] / b["sigma"] if c["R"] else None)
    js = []
    for j in range(1, c["n_fiadas"] + 1):
        z = round(c["Hb"] - (j - 1) * c["h_bloco"], 6)
        t = c["t2"] if c["n2"] and j <= c["n2"] else c["t"]
        q = ct.junta(z, t)
        js.append(K.verificar_junta(c, j, z, t, max(q["N"], 0.0), q["M"], abs(q["V"]), q["dM"]))
    arr = None
    if c["h"] > 0:
        t, q = c["tb"], ct.junta(c["Hp"], c["tb"])
        Md = max(c["gamma_f"] * q["M"] + (c["gamma_f"] if q["dM"] > 0 else 1) * q["dM"], 0.0)
        arr = {**q, **K.concreto(c, t, t - (c["t"] - c["d_v"]), barra(c["phi_v"], c["s_v"]), Md, c["gamma_f"] * abs(q["V"]), "Arranque de concreto")}
    sap = {}
    for nome, L in (("ponta", c["bp"]), ("talao", c["bt"])):
        if L > 0:
            q = ct.balanco(nome)
            V, M = max(q["V"], 0.0), max(q["M"], 0.0)
            sap[nome] = {"L": L, "V": V, "M": M, **K.concreto(c, c["hs"], c["d_s"], barra(c["phi_s"], c["s_s"]), c["gamma_f"] * M,
                                                             c["gamma_f"] * V, f"Sapata ({K.NOMES[nome]})")}
    W = sum(p["W"] for p in caso["pesos"])
    return {"fase": fase["nome"], "base": b, "juntas": js, "arranque": arr, "sapata": sap, "W": W,
            "residuo": ct.residuo, "residuo_rel": ct.residuo / max(b["N"] + b["U"], 1e-9)}


def quadro(c, res):
    """res: resultados.json. Verifica cada fase com o aterro completo e guarda o pior valor de cada verificação."""
    caso = res["caso"]
    fim_aterro = f"aterro_{len(caso['niveis']) - 1}"
    k0 = next((i for i, f in enumerate(res["fases"]) if f["nome"].endswith(fim_aterro)), 0)
    fases, avisos = [], []
    for f in res["fases"][k0:]:
        if not f.get("interfaces"):
            continue
        try:
            fases.append(verificar_fase(c, caso, f))
        except ValueError as e:
            avisos.append(f"Fase {f['nome']}: {e}.")
    v = []

    def item(nome, valor, limite, tipo, fase=None):
        v.append({"nome": nome, "valor": valor, "limite": limite, "tipo": tipo, "fase": fase,
                  "ok": limite is None or (valor >= limite if tipo == "min" else valor <= limite)})
    if res.get("FS"):
        item("FS global (ΣMsf)", res["FS"], c["FS_glob"], "min", "Safety")
    else:
        avisos.append("O FS global (ΣMsf) não foi lido.")
    mec = res.get("mecanismo")
    if mec and c["mec_min"] is not None and mec["razao"] < c["mec_min"]:
        avisos.append(f"No fim da Safety o muro anda {100 * mec['razao']:.0f}% do maior incremento do modelo, que fica em x = "
                      f"{mec['ponto_max'][0]:.2f} m, y = {mec['ponto_max'][1]:.2f} m".replace(".", ",")
                      + ". A ruptura é local e o ΣMsf não é o do muro. O do muro é maior ou igual a ele.")
    if fases:
        pior = lambda f, m=max: m(((f(x), x["fase"]) for x in fases), key=lambda q: q[0])       # noqa: E731
        val, fa = pior(lambda x: x["base"]["FS_desl"], min)
        item("Deslizamento na base", val, c["FS_desl"], "min", fa)
        val, fa = pior(lambda x: x["base"]["e_rel"])
        item("Excentricidade na base e/B", val, c["e_max"], "max", fa)
        if c["R"]:
            val, fa = pior(lambda x: x["base"]["FS_base"], min)
            item("Capacidade de carga da base", val, c["FS_base"], "min", fa)
        for rot, a, r in (("Flexocompressão da parede, Md/MRd", "Md", "M_Rd"), ("Cisalhamento da parede, Vd/VRd", "Vd", "V_Rd")):
            val, fa = pior(lambda x: max(j[a] / j[r] for j in x["juntas"]))        # noqa: B023
            item(rot, val, 1.0, "max", fa)
        partes = [("do arranque de concreto", lambda x: x["arranque"])] if c["h"] > 0 else []
        partes += [(f"da sapata ({K.NOMES[n]})", lambda x, n=n: x["sapata"][n]) for n in fases[0]["sapata"]]
        for rot, g in partes:
            val, fa = pior(lambda x: g(x)["As_nec"] / g(x)["As"])                  # noqa: B023
            item(f"Armadura {rot}, As,nec/As", val, 1.0, "max", fa)
            val, fa = pior(lambda x: g(x)["Vd"] / g(x)["V_Rd"])                    # noqa: B023
            item(f"Cisalhamento {rot}, Vd/VRd1", val, 1.0, "max", fa)
        for x in fases:
            if x["residuo_rel"] > 0.05:
                avisos.append(f"Fase {x['fase']}: as forças lidas nas interfaces não fecham o equilíbrio do muro em "
                              f"{100 * x['residuo_rel']:.0f}% da carga vertical. Refine a malha e confira.".replace(".", ",", 0))
    else:
        avisos.append("As tensões nas interfaces não foram lidas: as verificações da base, da parede e da sapata não foram feitas.")
    us = [(f["muro"]["ux_topo"], f["nome"]) for f in res["fases"] if f.get("muro")]
    if us:
        u, fa = max(us, key=lambda q: abs(q[0]))
        item("Deslocamento do topo, % de H", abs(u) / c["H"] * 100, c["u_max"], "max", fa)
    return {"quadro": v, "fases": fases, "avisos": avisos, "ok": bool(fases) and bool(res.get("FS")) and all(q["ok"] for q in v)}
