"""Entrada do muro de blocos: campos, explicações e conferência. Nenhum valor é assumido em silêncio: campo
obrigatório vazio é erro. Os nomes entre parênteses são os dos quadros do GEO5 Masonry Wall."""
from __future__ import annotations

import json
from pathlib import Path

GAMMA_W = 10.0      # kN/m³, o mesmo do GEO5


class ErroCaso(ValueError):
    pass


# (chave, quadro do GEO5, rótulo, unidade, explicação, obrigatório)
CAMPOS = [
    ("t", "Types of Blocks / Geometry", "Largura do bloco t (Width)", "m", "Largura do bloco, que é a espessura da parede.", True),
    ("h_bloco", "Types of Blocks / Geometry", "Altura do bloco (Height)", "m", "Altura de uma fiada, já com a junta de argamassa.", True),
    ("n_fiadas", "Geometry", "Número de fiadas (Number of blocks)", "–", "Quantidade de blocos na altura. Altura da parede = fiadas × altura do bloco.", True),
    ("fk", "Geometry", "Resistência característica da alvenaria f_k (Compressive strength of masonry)", "MPa", "Resistência à compressão da alvenaria. Com vazios cheios de graute, a menor entre alvenaria e graute.", True),
    ("bp", "Geometry", "Ponta da sapata v1 (toe)", "m", "Balanço da sapata na frente do muro.", True),
    ("bt", "Geometry", "Talão da sapata v2 (heel)", "m", "Balanço da sapata para dentro do aterro.", True),
    ("h", "Geometry", "Altura do arranque de concreto h", "m", "Trecho da parede em concreto, entre a sapata e a primeira fiada. Pode ser zero.", True),
    ("hs", "Geometry", "Altura da sapata xx", "m", "Espessura da sapata de concreto armado.", True),
    ("gamma_muro", "Material", "Peso específico do muro γ (Unit weight of wall)", "kN/m³", "Um valor só para a parede de blocos com graute e para a sapata, como no GEO5.", True),
    ("fck", "Material", "Concreto da sapata f_ck", "MPa", "Resistência do concreto (NBR 6118).", True),
    ("fyk", "Material", "Aço f_yk", "MPa", "Escoamento do aço das barras.", True),
    ("Es", "Material", "Módulo do aço E_s", "GPa", "Módulo de elasticidade do aço.", True),
    ("q", "Surcharge", "Sobrecarga q (Surcharge)", "kPa", "Uniforme, em todo o terreno atrás do muro.", True),
    ("zw", "Water", "Nível d'água atrás do muro z_w", "m", "Profundidade a partir do topo do muro. Vazio: sem água.", False),
    ("psi", "Foundation", "Ângulo de atrito base-solo ψ (Angle of friction base-soil)", "°", "Atrito entre a sapata e o solo de fundação.", True),
    ("a", "Foundation", "Adesão base-solo a (Cohesion base-soil)", "kPa", "Coesão no contato da base com o solo.", True),
    ("D", "Front face resistance", "Altura de solo na frente D (Soil thickness)", "m", "Medida da base da sapata até o terreno na frente. Só entra se a resistência na frente for considerada.", False),
    ("R", "Bearing capacity", "Capacidade de carga da fundação R (Bearing capacity of foundation soil)", "kPa", "Capacidade última. Vazio: a verificação não é feita, e a memória avisa.", False),
    ("FS_tomb", "Settings", "FS mínimo ao tombamento (Safety factor for overturning)", "–", "Momento resistente / momento de tombamento.", True),
    ("FS_desl", "Settings", "FS mínimo ao deslizamento (Safety factor for sliding resistance)", "–", "Força resistente / força atuante na base.", True),
    ("FS_base", "Settings", "FS mínimo da capacidade de carga (Safety factor for bearing capacity)", "–", "R / tensão na base.", False),
    ("e_max", "Settings", "Excentricidade máxima e/B (Maximum allowable eccentricity)", "–", "Limite da excentricidade da resultante, em fração da largura da base.", True),
    ("gamma_f", "Dimensioning", "Coeficiente de majoração γ_f (Design coefficient)", "–", "Multiplica os esforços de empuxo no dimensionamento.", True),
    ("gamma_M", "Settings", "Coeficiente da alvenaria γ_M", "–", "Divide f_k. O GEO5 usa 1,8 na verificação pela EN 1996-1-1.", True),
    ("gamma_c", "Settings", "Coeficiente do concreto γ_c", "–", "Divide f_ck (NBR 6118).", True),
    ("gamma_s", "Settings", "Coeficiente do aço γ_s", "–", "Divide f_yk (NBR 6118).", True),
    ("phi_v", "Dimensioning", "Barra vertical da parede ϕ (Profile)", "mm", "Diâmetro das barras na face do aterro.", True),
    ("s_v", "Dimensioning", "Espaçamento das barras verticais", "m", "Normalmente múltiplo do módulo dos vazios do bloco.", True),
    ("c_v", "Dimensioning", "Cobrimento da barra vertical (Cover)", "m", "Da face do aterro até a face da barra.", True),
    ("phi_s", "Dimensioning", "Barra da sapata ϕ", "mm", "Usada na ponta (embaixo) e no talão (em cima).", True),
    ("s_s", "Dimensioning", "Espaçamento das barras da sapata", "m", "Igual na ponta e no talão.", True),
    ("c_s", "Dimensioning", "Cobrimento da sapata", "m", "Da face do concreto até a face da barra.", True),
]
CAMADA = [("nome", "Camada", ""), ("espessura", "Espessura", "m"), ("gamma", "γ (Unit weight)", "kN/m³"),
          ("gamma_sat", "γsat (Saturated unit weight)", "kN/m³"), ("phi", "φ' (Angle of internal friction)", "°"),
          ("c", "c' (Cohesion of soil)", "kPa"), ("E", "E", "MPa"), ("nu", "ν (Poisson's ratio)", "–")]
OPCOES = {
    "empuxo": ("Stage settings", "Empuxo sobre o muro (Pressure acting on the wall)",
               {"ativo": "ativo: o muro pode se deslocar (active pressure)",
                "repouso": "em repouso: o muro não se desloca (pressure at rest)"}),
    "frente": ("Front face resistance", "Resistência na frente (Type of resistance)",
               {"nenhuma": "não considerar (not considered)", "repouso": "empuxo em repouso (pressure at rest)",
                "passivo": "empuxo passivo (passive pressure)"}),
    "subpressao": ("Water", "Subpressão na base (Uplift in foundation bottom)",
                   {"sim": "considerar, triangular do talão até a ponta", "nao": "não considerar"}),
}


def _n(d, k, onde, obrig=True):
    v = d.get(k)
    if v in (None, ""):
        if obrig:
            raise ErroCaso(f"{onde}: falta preencher")
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ErroCaso(f"{onde}: valor inválido ({v!r})") from None


def normalizar(d):
    c = {"nome": str(d.get("nome") or "Muro de blocos")}
    for k, _, rot, _, _, obrig in CAMPOS:
        c[k] = _n(d, k, rot, obrig)
    for k, (_, rot, ops) in OPCOES.items():
        if d.get(k) not in ops:
            raise ErroCaso(f"{rot}: escolha uma opção")
        c[k] = d[k]
    if c["n_fiadas"] != int(c["n_fiadas"]) or c["n_fiadas"] < 1:
        raise ErroCaso("Número de fiadas: use um número inteiro a partir de 1")
    c["n_fiadas"] = int(c["n_fiadas"])
    nulos = {"q", "a", "h", "bp", "bt", "D", "zw", "psi"}
    for k, _, rot, *_ in CAMPOS:
        if c[k] is not None and (c[k] < 0 or (c[k] == 0 and k not in nulos)):
            raise ErroCaso(f"{rot}: tem de ser positivo")
    if c["R"] is not None and c["FS_base"] is None:
        raise ErroCaso("FS mínimo da capacidade de carga: falta preencher (R foi informada)")
    if c["frente"] != "nenhuma" and not c["D"]:
        raise ErroCaso("Altura de solo na frente D: falta preencher (a resistência na frente foi considerada)")
    c["Hb"] = c["n_fiadas"] * c["h_bloco"]
    c["Hp"] = c["Hb"] + c["h"]            # altura da parede até a sapata
    c["H"] = c["Hp"] + c["hs"]
    c["B"] = c["bp"] + c["t"] + c["bt"]
    c["d_v"] = c["t"] - c["c_v"] - c["phi_v"] / 2000
    c["d_s"] = c["hs"] - c["c_s"] - c["phi_s"] / 2000
    if c["d_v"] <= 0 or c["d_s"] <= 0:
        raise ErroCaso("O cobrimento não cabe na seção (altura útil negativa)")
    if not d.get("camadas"):
        raise ErroCaso("Falta a tabela de camadas do solo")
    cams, z = [], 0.0
    for i, cm in enumerate(d["camadas"], 1):
        x = {"nome": str(cm.get("nome") or f"Camada {i}")}
        for k, rot, _ in CAMADA[1:]:
            x[k] = _n(cm, k, f"Camada {i}, {rot}")
        if x["espessura"] <= 0 or not 0 <= x["phi"] < 90 or x["c"] < 0 or x["gamma_sat"] <= GAMMA_W or not 0 < x["nu"] < .5:
            raise ErroCaso(f"Camada {i}: confira espessura, φ', c', γsat e ν")
        x["Eoed"] = x["E"] * 1000 * (1 - x["nu"]) / ((1 + x["nu"]) * (1 - 2 * x["nu"]))
        x["z1"], x["z2"] = z, z + x["espessura"]
        z = x["z2"]
        cams.append(x)
    if len({x["nome"] for x in cams}) < len(cams):
        raise ErroCaso("Cada camada precisa de um nome diferente")
    if z < c["H"] - 1e-9:
        raise ErroCaso(f"As camadas somam {z:.2f} m e o muro tem {c['H']:.2f} m: complete o perfil até a base ou abaixo")
    c["camadas"] = cams
    return c


def ler(arq):
    return json.loads(Path(arq).read_text(encoding="utf-8-sig"))
