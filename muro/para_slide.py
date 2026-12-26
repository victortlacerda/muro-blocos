"""Adaptador do muro de blocos para o módulo slide_global (botão "Verificar estabilidade global"). Formato em slide_global/LEIA.md."""
from __future__ import annotations

from .caso import CAMPOS, GAMMA_W, QUANDO, normalizar
from .cunha import y_terreno
from .geometria import muro as poligonos

DE_CAMADA = [("espessura", "espessura", "m"), ("gamma", "γ, peso específico natural", "kN/m³"), ("phi", "φ′, ângulo de atrito efetivo", "°"),
             ("c", "c′, coesão efetiva", "kPa")]
GAMMA_SAT = ("gamma_sat", "γsat, peso específico saturado", "kN/m³")
# o que o modelo do Slide usa da entrada; os outros campos podem estar vazios
USADOS = {"t", "h_bloco", "n_fiadas", "t2", "n2", "bp", "bt", "h", "hs", "x1", "x2", "x3", "gamma_muro", "q", "ter_d", "ter_s", "ter_x1", "ter_x2",
          "ter_x3", "ter_x4", "ter_z1", "ter_z2"}


def _vazio(v):
    return v is None or not str(v).strip()


def _num(v):
    return float(str(v).replace(",", "."))


def _usa_frente(caso):
    return caso.get("frente", "nenhuma") != "nenhuma"


def campos(caso):
    return []


def pendencias(caso, respostas):
    """O que falta para o Slide. onde = "caso": a resposta vai para o formulário; "slide": vale só para o modelo."""
    out = []
    for k, _, rot, un, _, obrig in CAMPOS:
        op, vals = QUANDO.get(k, (None, None))
        if k in USADOS and (caso.get(op) in vals if op else obrig) and _vazio(caso.get(k)):
            out.append({"id": k, "onde": "caso", "rotulo": rot, "un": un})
    for i, cm in enumerate(caso.get("camadas") or []):
        nome = cm.get("nome") or f"Camada {i + 1}"
        out += [{"id": f"camadas.{i}.{k}", "onde": "caso", "rotulo": f"{nome}: {r}", "un": un}
                for k, r, un in DE_CAMADA + ([] if _vazio(caso.get("zw")) else [GAMMA_SAT]) if _vazio(cm.get(k))]
    if _usa_frente(caso):
        if _vazio(caso.get("D")):
            out.append({"id": "D", "onde": "caso", "rotulo": "Altura de solo na frente D", "un": "m"})
    elif "D_frente" not in respostas:
        out.append({"id": "D_frente", "onde": "slide", "rotulo": "Altura de solo na frente do muro, da base da sapata até o terreno", "un": "m", "sugestao": 0,
                    "dica": "O cálculo do muro não considera a resistência na frente, mas o Slide precisa da cota do terreno ali. Zero: terreno na cota da base, "
                            "a favor da segurança. O valor só vale para o modelo do Slide."})
    altura = ("n_fiadas", "h_bloco", "h", "hs")
    if not _vazio(caso.get("zw")) and "na_frente" not in respostas and not any(_vazio(caso.get(k)) for k in altura):
        n, hb, h, hs = (_num(caso[k]) for k in altura)
        out.append({"id": "na_frente", "onde": "slide", "rotulo": "Nível d'água na frente do muro, abaixo do topo", "un": "m",
                    "sugestao": round(max(_num(caso["zw"]), n * hb + h + hs), 3),
                    "dica": "O Slide precisa da linha d'água até a frente do modelo. O valor sugerido é a cota da base da sapata, ou a do nível d'água de trás "
                            "se ele for mais fundo."})
    return out


def _completo(caso):
    """A entrada com os campos que o Slide não usa preenchidos, só para passar na conferência do programa."""
    c = {**caso, "empuxo": "ativo", "empuxo_parede": "igual", "frente": "nenhuma", "subpressao": "nao", "R": None}
    neutro = {"c_v": .001, "c_s": .001, "phi_v": 1, "phi_s": 1}
    for k, *_, obrig in CAMPOS:
        if obrig and k not in USADOS and _vazio(c.get(k)):
            c[k] = neutro.get(k, 1)
    c["camadas"] = [{**cm, **{k: v for k, v in (("E", 1), ("nu", .3), ("gamma_sat", max(_num(cm["gamma"]), GAMMA_W + 1))) if _vazio(cm.get(k))}}
                    for cm in caso.get("camadas") or []]
    return c


def dados(caso, op, respostas):
    """O projeto no formato de slide_global/LEIA.md. Eixos: x = 0 na ponta da sapata, y = 0 no topo do muro."""
    c = normalizar(_completo(caso))
    D = _num(caso["D"]) if _usa_frente(caso) else _num(respostas["D_frente"])
    H, Hp, Hb, B, bp, x0 = c["H"], c["Hp"], c["Hb"], c["B"], c["bp"], c["bp"] + c["t"]
    if not 0 <= D < H:
        raise ValueError("Altura de solo na frente: tem de ficar entre zero e a altura do muro")
    zf, ter = H - D, c["terreno"]
    # face da frente, do terreno até o topo
    sup = [(bp, -zf)] if zf < Hp - 1e-9 else [(0.0, -zf), (0.0, -Hp), (bp, -Hp)]
    sup += [(bp, 0.0), (x0, 0.0)]
    # terreno atrás: se ele começa abaixo do degrau da parede, a linha contorna o degrau
    zt, a, ini = Hb - (c["n2"] or 0) * c["h_bloco"], 0.0, x0
    if c["n2"] and -ter[0][1] > zt + 1e-9:
        a, ini = c["t2"] - c["t"], bp + c["t2"]
        sup += [(x0, -zt), (ini, -zt), (ini, y_terreno(ter, a))]
    sup += [(x0 + x, y) for x, y in ter if x > a + 1e-9 or not a]
    sup = [p for i, p in enumerate(sup) if not i or p != sup[i - 1]]
    mats = {f"S{i}": {k: cm[k] for k in ("nome", "gamma", "gamma_sat", "c", "phi")} for i, cm in enumerate(c["camadas"], 1)}
    mats["MURO"] = {"nome": "Muro", "gamma": c["gamma_muro"], "infinito": True, "cor": "#9AA0A8"}
    na = None
    if c["zw"] is not None:
        zw, zn = c["zw"], _num(respostas["na_frente"])
        xb = x0 if zw < zt else bp + c["tb"] if zw < Hp else B
        na = [(bp if zn < Hp else 0.0, -zn), (xb, -zw)]
    dente_no_talao = c["dente"] and c["x3"] == 0
    return {"nome": c["nome"], "avisos": [], "H": H, "topo": 0.0, "pe": (0.0, -H), "tras": (B, -(H + (c["dente"] if dente_no_talao else 0))), "superficie": sup,
            "muro": _juntar([p for _, _, p in poligonos(c)]), "trechos": [], "materiais": mats,
            "camadas": [{"material": f"S{i}", "y_base": -cm["z2"]} for i, cm in enumerate(c["camadas"], 1)], "na": na, "gamma_w": GAMMA_W,
            "cargas": [{"nome": f"Sobrecarga q = {c['q']:g} kPa".replace(".", ","), "x1": ini, "x2": None, "q": c["q"]}], "circulo": None}


def _juntar(pols):
    """Parede, sapata, arranque e dente num bloco só: as fiadas não viram divisas no modelo."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    u = unary_union([Polygon([(round(x, 6), round(-z, 6)) for x, z in p]) for p in pols]).simplify(0)
    return [{"material": "MURO", "pts": list(u.exterior.coords)[:-1]}]
