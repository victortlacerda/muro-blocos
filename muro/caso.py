"""Entrada do muro de blocos: campos, explicações e conferência. Nenhum valor é assumido em silêncio: campo
obrigatório vazio é erro. Os nomes entre parênteses são os dos quadros do GEO5 Masonry Wall."""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import terreno as T

GAMMA_W = 10.0      # kN/m³, o mesmo do GEO5


class ErroCaso(ValueError):
    pass


# (chave, quadro do GEO5, rótulo, unidade, explicação, obrigatório)
CAMPOS = [
    ("t", "Geometry", "Largura do bloco t (Width)", "m", "Largura do bloco, que é a espessura da parede.", True),
    ("h_bloco", "Geometry", "Altura do bloco (Height)", "m", "Altura de uma fiada, já com a junta de argamassa.", True),
    ("n_fiadas", "Geometry", "Número de fiadas (Number of blocks)", "–", "Quantidade de blocos na altura. Altura da parede = fiadas × altura do bloco.", True),
    ("t2", "Geometry", "Largura dos blocos de baixo t2 (Row 2)", "m", "Largura total. No GEO5 são dois blocos lado a lado: um de largura t e outro que completa t2.", False),
    ("n2", "Geometry", "Fiadas de baixo com a largura t2 (Number)", "–", "Quantas das fiadas, contadas de baixo, usam o bloco t2. Só nas formas com duas larguras.", False),
    ("fk", "Geometry", "Resistência característica da alvenaria fk (Compressive strength of masonry)", "MPa", "Resistência à compressão da alvenaria. Com vazios cheios de graute, a menor entre alvenaria e graute.", True),
    ("fvk", "Geometry", "Resistência característica ao cisalhamento da alvenaria fvk (Characteristic shear strength)", "MPa", "Sem a parcela da armadura, que o programa soma.", True),
    ("bp", "Geometry", "Ponta da sapata v1 (toe)", "m", "Balanço da sapata na frente do muro.", True),
    ("bt", "Geometry", "Talão da sapata v2 (heel)", "m", "Balanço da sapata para dentro do aterro.", True),
    ("h", "Geometry", "Altura do arranque de concreto h", "m", "Trecho da parede em concreto, entre a sapata e a primeira fiada. Pode ser zero.", True),
    ("hs", "Geometry", "Altura da sapata xx", "m", "Espessura da sapata de concreto armado.", True),
    ("x1", "Geometry", "Altura da sapata com o dente x1", "m", "Do topo da sapata até o fundo do dente. Só nas formas com dente.", False),
    ("x2", "Geometry", "Largura do dente x2", "m", "Só nas formas com dente.", False),
    ("x3", "Geometry", "Distância do dente à ponta do talão x3", "m", "Só nas formas com dente.", False),
    ("gamma_muro", "Material", "Peso específico do muro γ (Unit weight of wall)", "kN/m³", "Um valor só para a parede de blocos com graute e para a sapata, como no GEO5.", True),
    ("fck", "Material", "Concreto da sapata fck", "MPa", "Resistência do concreto (NBR 6118).", True),
    ("fyk", "Material", "Aço fyk", "MPa", "Escoamento do aço das barras.", True),
    ("Es", "Material", "Módulo do aço Es", "GPa", "Módulo de elasticidade do aço.", True),
    ("q", "Surcharge", "Sobrecarga q (Surcharge)", "kPa", "Uniforme, em todo o terreno atrás do muro.", True),
    ("zw", "Water", "Nível d'água atrás do muro zw", "m", "Profundidade a partir do topo do muro. Vazio: sem água.", False),
    ("psi", "Foundation", "Ângulo de atrito base-solo ψ (Angle of friction base-soil)", "°", "Atrito entre a sapata e o solo de fundação.", True),
    ("a", "Foundation", "Adesão base-solo a (Cohesion base-soil)", "kPa", "Coesão no contato da base com o solo.", True),
    ("D", "Front face resistance", "Altura de solo na frente D (Soil thickness)", "m", "Medida da base da sapata até o terreno na frente. Só entra se a resistência na frente for considerada.", False),
    ("R", "Bearing capacity", "Capacidade de carga da fundação R (Bearing capacity of foundation soil)", "kPa", "Capacidade última. Vazio: a verificação não é feita, e a memória avisa.", False),
    ("FS_tomb", "Settings", "FS mínimo ao tombamento (Safety factor for overturning)", "–", "Momento resistente / momento de tombamento.", True),
    ("FS_desl", "Settings", "FS mínimo ao deslizamento (Safety factor for sliding resistance)", "–", "Força resistente / força atuante na base.", True),
    ("FS_base", "Settings", "FS mínimo da capacidade de carga (Safety factor for bearing capacity)", "–", "R / tensão na base.", False),
    ("e_max", "Settings", "Excentricidade máxima e/B (Maximum allowable eccentricity)", "–", "Limite da excentricidade da resultante, em fração da largura da base.", True),
    ("gamma_f", "Dimensioning", "Coeficiente de majoração γf (Design coefficient)", "–", "Multiplica os esforços de empuxo no dimensionamento.", True),
    ("gamma_M", "Settings", "Coeficiente da alvenaria γM", "–", "Divide fk. O GEO5 usa 1,8 na verificação pela EN 1996-1-1.", True),
    ("gamma_c", "Settings", "Coeficiente do concreto γc", "–", "Divide fck (NBR 6118).", True),
    ("gamma_s", "Settings", "Coeficiente do aço γs", "–", "Divide fyk (NBR 6118).", True),
    ("phi_v", "Dimensioning", "Barra vertical da parede ϕ (Profile)", "mm", "Diâmetro das barras na face do aterro.", True),
    ("s_v", "Dimensioning", "Espaçamento das barras verticais", "m", "Normalmente múltiplo do módulo dos vazios do bloco.", True),
    ("c_v", "Dimensioning", "Cobrimento da barra vertical (Cover)", "m", "Da face do aterro até a face da barra.", True),
    ("phi_s", "Dimensioning", "Barra da sapata ϕ", "mm", "Usada na ponta (embaixo) e no talão (em cima).", True),
    ("s_s", "Dimensioning", "Espaçamento das barras da sapata", "m", "Igual na ponta e no talão.", True),
    ("c_s", "Dimensioning", "Cobrimento da sapata", "m", "Da face do concreto até a face da barra.", True),
]
CAMPOS += [(k, "Terrain", rot, un, exp, False) for k, rot, un, exp in T.CAMPOS]
CAMADA = [("nome", "Camada", ""), ("espessura", "Espessura", "m"), ("gamma", "γ (Unit weight)", "kN/m³"),
          ("gamma_sat", "γsat (Saturated unit weight)", "kN/m³"), ("phi", "φ' (Angle of internal friction)", "°"),
          ("c", "c' (Cohesion of soil)", "kPa"), ("E", "E", "MPa"), ("nu", "ν (Poisson's ratio)", "–")]
FORMAS = {"simples": "parede de uma largura, sem dente", "dente": "parede de uma largura, com dente na sapata",
          "dois": "duas larguras de bloco, sem dente", "dois_dente": "duas larguras de bloco, com dente na sapata"}
# campos que só valem para algumas escolhas: campo -> (opção, valores)
QUANDO = {**{k: ("forma", ["dois", "dois_dente"]) for k in ("t2", "n2")},
          **{k: ("forma", ["dente", "dois_dente"]) for k in ("x1", "x2", "x3")},
          **{k: ("terreno_tipo", T.usa(k)) for k in ("ter_d", "ter_s", "ter_x1", "ter_x2", "ter_x3", "ter_x4", "ter_z1", "ter_z2")},
          "terreno_pts": ("terreno_tipo", [T.PONTOS]), "D": ("frente", ["repouso", "passivo"])}
OPCOES = {
    "forma": ("Geometry", "Forma do muro", FORMAS),
    "terreno_tipo": ("Terrain", "Terreno atrás do muro", {t: d for t, (d, _) in T.TIPOS.items()}),
    "empuxo": ("Stage settings", "Empuxo sobre o muro (Pressure acting on the wall)",
               {"ativo": "ativo: o muro pode se deslocar (active pressure)",
                "repouso": "em repouso: o muro não se desloca (pressure at rest)"}),
    "empuxo_parede": ("Stage settings", "Empuxo para verificar a parede de blocos",
                      {"repouso": "em repouso, como o GEO5 faz no Dimensioning", "igual": "igual ao empuxo sobre o muro"}),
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
    d = {"empuxo_parede": "repouso", "forma": "simples", "terreno_tipo": T.PLANO, **d}
    for k, (_, rot, ops) in OPCOES.items():
        if d.get(k) not in ops:
            raise ErroCaso(f"{rot}: escolha uma opção")
        c[k] = d[k]
    nulos = {"q", "a", "h", "bp", "bt", "zw", "psi", "x3", "ter_h", "ter_x1", "ter_x3"}
    for k, _, rot, _, _, obrig in CAMPOS:
        if k in QUANDO:
            op, vals = QUANDO[k]
            c[k] = _n(d, k, rot, True) if c[op] in vals else None
        else:
            c[k] = _n(d, k, rot, obrig)
        if c[k] is not None and (c[k] < 0 or (c[k] == 0 and k not in nulos)):
            raise ErroCaso(f"{rot}: tem de ser positivo")
    for k in ("n_fiadas", "n2"):
        if c[k] is not None:
            if c[k] != int(c[k]):
                raise ErroCaso("O número de fiadas tem de ser inteiro")
            c[k] = int(c[k])
    if c["R"] is not None and c["FS_base"] is None:
        raise ErroCaso("FS mínimo da capacidade de carga: falta preencher (R foi informada)")
    c["terreno_pts"] = str(d.get("terreno_pts") or "")
    c["Hb"] = round(c["n_fiadas"] * c["h_bloco"], 6)
    c["Hp"] = round(c["Hb"] + c["h"], 6)           # altura da parede até a sapata
    c["H"] = round(c["Hp"] + c["hs"], 6)
    if c["n2"] is not None and (c["n2"] >= c["n_fiadas"] or c["t2"] <= c["t"]):
        raise ErroCaso("Forma com duas larguras: t2 tem de ser maior que t, e as fiadas de baixo, menos que o total")
    c["tb"] = c["t2"] or c["t"]                    # largura no pé da parede
    c["B"] = round(c["bp"] + c["tb"] + c["bt"], 6)
    if c["x1"] is not None and (c["x1"] <= c["hs"] or c["x2"] + c["x3"] > c["B"]):
        raise ErroCaso("Dente: x1 tem de ser maior que a altura da sapata, e x2 + x3 têm de caber na base")
    c["dente"] = round(c["x1"] - c["hs"], 6) if c["x1"] else 0.0
    # terreno: poligonal a partir da face de trás do topo do muro, y para cima
    try:
        c["terreno"] = T.perfil(c, 60 * c["H"])
    except ValueError as e:
        raise ErroCaso(str(e)) from None
    if -c["terreno"][0][1] >= c["Hb"]:
        raise ErroCaso("Terreno: h tem de ser menor que a altura da parede")
    c["plano"] = c["terreno_tipo"] == T.PLANO and not c["ter_h"]
    c["terreno_empuxo"] = T.sem_degraus(c["terreno"])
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
    # talude que o próprio atrito do aterro não segura
    phi, tt = cams[0]["phi"], c["terreno_tipo"]
    m = max((b[1] - a[1]) / (b[0] - a[0]) if b[0] > a[0] else 0.0 for a, b in zip(c["terreno"], c["terreno"][1:]))
    if m >= math.tan(math.radians(phi)) and (tt == "inclinado" or cams[0]["c"] == 0):
        raise ErroCaso(f"Terreno: o talude sobe {math.degrees(math.atan(m)):.1f}°, e o solo da primeira camada tem φ' = {phi:.1f}°. "
                       "Ele não se sustenta. Use um talude mais suave")
    if len({x["nome"] for x in cams}) < len(cams):
        raise ErroCaso("Cada camada precisa de um nome diferente")
    if z < c["H"] + c["dente"] - 1e-9:
        raise ErroCaso(f"As camadas somam {z:.2f} m e o muro tem {c['H'] + c['dente']:.2f} m: complete o perfil até a base ou abaixo")
    c["camadas"] = cams
    return c


def ler(arq):
    return json.loads(Path(arq).read_text(encoding="utf-8-sig"))
