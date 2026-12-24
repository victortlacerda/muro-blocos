"""Entrada do muro de blocos no PLAXIS 2D: campos, explicações e conferência. Campo obrigatório vazio é erro: nenhum
valor é assumido em silêncio. Entre parênteses, o nome do campo no PLAXIS."""
from __future__ import annotations

from .. import caso as C
from .. import terreno as T
from ..caso import ErroCaso

MALHAS = {"very coarse": 0.1, "coarse": 0.067, "medium": 0.05, "fine": 0.035, "very fine": 0.025}
MODELOS = {"MC": ["MC"], "HS": ["HS"], "MC e HS": ["MC", "HS"]}

G_GEO, G_MAT, G_INT, G_TER = "Structures: parede e sapata", "Materials: parede e concreto", "Interfaces: base da sapata", "Structures: terreno"
G_AGU, G_CAR, G_FAS, G_MOD = "Flow conditions: água", "Line load: sobrecarga", "Staged construction: fases", "Project properties e Mesh"
G_HS, G_ARM, G_LIM = "Materials: Hardening Soil", "Armadura da parede e da sapata", "Critérios de verificação"

# (chave, quadro, rótulo, unidade, explicação, obrigatório)
CAMPOS = [
    ("t", G_GEO, "Largura do bloco t", "m", "Largura do bloco, que é a espessura da parede.", True),
    ("h_bloco", G_GEO, "Altura do bloco", "m", "Altura de uma fiada, já com a junta de argamassa.", True),
    ("n_fiadas", G_GEO, "Número de fiadas", "–", "Quantidade de blocos na altura. Altura da parede = fiadas × altura do bloco.", True),
    ("t2", G_GEO, "Largura dos blocos de baixo t2", "m", "Largura total da parte de baixo da parede. Só nas formas com duas larguras.", False),
    ("n2", G_GEO, "Fiadas de baixo com a largura t2", "–", "Quantas das fiadas, contadas de baixo, têm a largura t2.", False),
    ("bp", G_GEO, "Ponta da sapata v1", "m", "Balanço da sapata na frente do muro.", True),
    ("bt", G_GEO, "Talão da sapata v2", "m", "Balanço da sapata para dentro do aterro.", True),
    ("h", G_GEO, "Altura do arranque de concreto h", "m", "Trecho da parede em concreto, entre a sapata e a primeira fiada. Pode ser zero.", True),
    ("hs", G_GEO, "Altura da sapata xx", "m", "Espessura da sapata de concreto armado.", True),
    ("x1", G_GEO, "Altura da sapata com o dente x1", "m", "Do topo da sapata até o fundo do dente. Só nas formas com dente.", False),
    ("x2", G_GEO, "Largura do dente x2", "m", "Só nas formas com dente.", False),
    ("x3", G_GEO, "Distância do dente à ponta do talão x3", "m", "Só nas formas com dente.", False),
    ("D", G_GEO, "Altura de solo na frente D", "m", "Da base da sapata até o terreno na frente. Zero: a frente fica livre, na cota da base. "
     "Se for maior que zero, o solo é modelado e o PLAXIS dá a reação dele.", True),
    ("gamma_muro", G_MAT, "Peso específico do muro (Unsaturated unit weight, γunsat)", "kN/m³", "Um valor só para a parede de blocos com graute e para o concreto.", True),
    ("E_alv", G_MAT, "Módulo da alvenaria (Young's modulus, E'ref)", "GPa", "A parede é um volume Linear elastic, Non-porous. A EN 1996-1-1 sugere E = 1000·fk.", True),
    ("nu_alv", G_MAT, "Poisson da alvenaria (Poisson's ratio, ν)", "–", "Deformação lateral da parede.", True),
    ("E_conc", G_MAT, "Módulo do concreto (Young's modulus, E'ref)", "GPa", "Sapata, arranque e dente. A NBR 6118, item 8.2.8, dá o módulo secante a partir do fck.", True),
    ("nu_conc", G_MAT, "Poisson do concreto (Poisson's ratio, ν)", "–", "A NBR 6118, item 8.2.9, usa 0,2.", True),
    ("fk", G_MAT, "Resistência característica da alvenaria fk", "MPa", "Resistência à compressão. Com vazios cheios de graute, a menor entre alvenaria e graute.", True),
    ("fvk", G_MAT, "Resistência característica ao cisalhamento da alvenaria fvk", "MPa", "Sem a parcela da armadura, que o programa soma.", True),
    ("fck", G_MAT, "Concreto da sapata fck", "MPa", "Resistência do concreto (NBR 6118).", True),
    ("fyk", G_MAT, "Aço fyk", "MPa", "Escoamento do aço das barras.", True),
    ("Es", G_MAT, "Módulo do aço Es", "GPa", "Módulo de elasticidade do aço.", True),
    ("psi", G_INT, "Atrito base-solo (Friction angle φ' da interface)", "°", "A interface embaixo da sapata tem material próprio (Material mode: Custom) com este ângulo e Rinter = 1.", True),
    ("a", G_INT, "Adesão base-solo (Cohesion c'ref da interface)", "kPa", "Coesão no contato da base com o solo.", True),
    ("zw", G_AGU, "Nível d'água atrás do muro zw", "m", "Profundidade a partir do topo do muro. Vazio: sem água.", False),
    ("zwf", G_AGU, "Nível d'água na frente do muro", "m", "Profundidade a partir do topo do muro. Só com água atrás. Entre os dois níveis, embaixo do muro, a linha é reta.", False),
    ("q", G_CAR, "Sobrecarga q (Line load, qy)", "kPa", "Vertical, por metro de projeção horizontal, em todo o terreno atrás do muro.", True),
    ("dz_aterro", G_FAS, "Espessura máxima da camada de aterro", "m", "O aterro sobe em camadas, uma fase para cada. As divisas entre solos também separam as fases.", True),
    ("max_passos", G_FAS, "Máximo de passos por fase (Max steps)", "–", "Se uma fase parar antes do fim por falta de passos, aumente.", True),
    ("passos_safety", G_FAS, "Passos da fase Safety (Max steps)", "–", "O PLAXIS usa todos. Aumente se a curva do ΣMsf não ficar horizontal. Cada passo é guardado e ocupa disco.", True),
    ("cont_lat", G_MOD, "Distância lateral do contorno (Model contour)", "× H", "Quanto o modelo vai além da sapata, para cada lado, em alturas do muro.", True),
    ("cont_fundo", G_MOD, "Profundidade do contorno (Model contour)", "× H", "Quanto o modelo desce abaixo da base, em alturas do muro. A última camada de solo vai até lá.", True),
    ("c_min", G_MOD, "Coesão mínima no PLAXIS (c'ref)", "kPa", "Solo com c' menor entra com este valor, para o cálculo convergir. Coesão a mais aumenta a resistência: use o menor valor que calcular.", True),
    ("hs_fator_Eoed", G_HS, "Eoed,ref / E50,ref", "–", "O E de cada camada entra como E50,ref.", True),
    ("hs_fator_Eur", G_HS, "Eur,ref / E50,ref", "–", "Rigidez de descarga e recarga.", True),
    ("hs_m", G_HS, "Expoente m (power m)", "–", "Quanto a rigidez cresce com a tensão.", True),
    ("hs_pref", G_HS, "Tensão de referência pref", "kPa", "Tensão em que valem as rigidezes.", True),
    ("hs_nu_ur", G_HS, "Poisson de descarga e recarga νur", "–", "", True),
    ("phi_v", G_ARM, "Barra vertical da parede ϕ", "mm", "Diâmetro das barras na face do aterro.", True),
    ("s_v", G_ARM, "Espaçamento das barras verticais", "m", "Normalmente múltiplo do módulo dos vazios do bloco.", True),
    ("c_v", G_ARM, "Cobrimento da barra vertical", "m", "Da face do aterro até a face da barra.", True),
    ("phi_s", G_ARM, "Barra da sapata ϕ", "mm", "Usada na ponta (embaixo) e no talão (em cima).", True),
    ("s_s", G_ARM, "Espaçamento das barras da sapata", "m", "Igual na ponta e no talão.", True),
    ("c_s", G_ARM, "Cobrimento da sapata", "m", "Da face do concreto até a face da barra.", True),
    ("FS_glob", G_LIM, "FS global mínimo (ΣMsf)", "–", "Fator da fase Safety, que reduz c' e tan φ' do solo até a ruptura.", True),
    ("FS_desl", G_LIM, "FS mínimo ao deslizamento na base", "–", "Resistência da base dividida pela força horizontal, com as tensões lidas nas interfaces.", True),
    ("e_max", G_LIM, "Excentricidade máxima e/B", "–", "Limite da excentricidade da resultante na base, em fração da largura.", True),
    ("u_max", G_LIM, "Deslocamento máximo do topo", "% de H", "Limite do deslocamento horizontal do topo do muro. Vazio: o deslocamento é informado, sem limite.", False),
    ("mec_min", G_LIM, "Movimento mínimo do muro na ruptura", "–", "Incremento de deslocamento do muro dividido pelo maior do modelo, no fim da Safety. "
     "Abaixo disso, a ruptura é local e não passa pelo muro, e o programa avisa. Vazio: só informa.", False),
    ("R", G_LIM, "Capacidade de carga da fundação R", "kPa", "Capacidade última. Vazio: não compara. A ruptura da fundação já entra no ΣMsf.", False),
    ("FS_base", G_LIM, "FS mínimo da capacidade de carga", "–", "R / tensão na base. Só com R.", False),
    ("gamma_f", G_LIM, "Coeficiente de majoração γf", "–", "Multiplica os esforços lidos do PLAXIS no dimensionamento.", True),
    ("gamma_M", G_LIM, "Coeficiente da alvenaria γM", "–", "Divide fk (EN 1996-1-1).", True),
    ("gamma_c", G_LIM, "Coeficiente do concreto γc", "–", "Divide fck (NBR 6118).", True),
    ("gamma_s", G_LIM, "Coeficiente do aço γs", "–", "Divide fyk (NBR 6118).", True),
]
CAMPOS += [(k, G_TER, rot, un, exp, False) for k, rot, un, exp in T.CAMPOS]
CAMADA = [("nome", "Camada", ""), ("espessura", "Espessura", "m"), ("gamma", "γunsat", "kN/m³"), ("gamma_sat", "γsat", "kN/m³"),
          ("phi", "φ' (phi)", "°"), ("c", "c'ref", "kPa"), ("psi", "ψ (psi, dilatância)", "°"), ("E", "E'ref ou E50,ref", "MPa"),
          ("nu", "ν (nu)", "–"), ("Rinter", "Rinter", "–")]
OPCOES = {
    "forma": (G_GEO, "Forma do muro", C.FORMAS),
    "terreno_tipo": (G_TER, "Terreno atrás do muro", {t: d for t, (d, _) in T.TIPOS.items()}),
    "modelo_solo": (G_MOD, "Modelo do solo (Material model)", {"MC": "Mohr-Coulomb", "HS": "Hardening Soil", "MC e HS": "os dois, um cálculo para cada"}),
    "malha": (G_MOD, "Malha (Element distribution)", {k: k for k in MALHAS}),
}
QUANDO = {**{k: v for k, v in C.QUANDO.items() if k != "D"},
          **{k: ("modelo_solo", ["HS", "MC e HS"]) for k in ("hs_fator_Eoed", "hs_fator_Eur", "hs_m", "hs_pref", "hs_nu_ur")}}
PODE_ZERO = {"q", "a", "h", "bp", "bt", "D", "zw", "psi", "x3", "ter_h", "ter_x1", "ter_x3", "nu_alv", "nu_conc", "hs_m"}
CONEXAO = {"porta": 10000, "exe": r"C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe",
           "python": r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages"}


def normalizar(d):
    """Caso completo: a geometria e as resistências de caso.normalizar mais os campos do PLAXIS."""
    d = {"forma": "simples", "terreno_tipo": T.PLANO, **d}
    for k, (_, rot, ops) in OPCOES.items():
        if d.get(k) not in ops:
            raise ErroCaso(f"{rot}: escolha uma opção")
    v = {}
    for k, _, rot, _, _, obrig in CAMPOS:
        usa = k not in QUANDO or d[QUANDO[k][0]] in QUANDO[k][1]
        v[k] = C._n(d, k, rot, k in QUANDO or obrig) if usa else None
        if v[k] is not None and (v[k] < 0 or (v[k] == 0 and k not in PODE_ZERO)):
            raise ErroCaso(f"{rot}: tem de ser positivo")
    if v["zw"] is not None and v["zwf"] is None:
        raise ErroCaso("Nível d'água na frente do muro: falta preencher (há água atrás)")
    if v["R"] is not None and v["FS_base"] is None:
        raise ErroCaso("FS mínimo da capacidade de carga: falta preencher (R foi informada)")
    for k, rot in (("nu_alv", "Poisson da alvenaria"), ("nu_conc", "Poisson do concreto"), ("hs_nu_ur", "Poisson νur")):
        if v[k] is not None and v[k] >= 0.5:
            raise ErroCaso(f"{rot}: tem de ser menor que 0,5")
    for k, rot in (("max_passos", "Máximo de passos por fase"), ("passos_safety", "Passos da fase Safety")):
        if v[k] != int(v[k]):
            raise ErroCaso(f"{rot}: tem de ser inteiro")
        v[k] = int(v[k])
    extras = []
    for i, cm in enumerate(d.get("camadas") or [], 1):
        x = {k: C._n(cm, k, f"Camada {i}, {rot}") for k, rot in (("psi", "ψ"), ("Rinter", "Rinter"))}
        if not 0 <= x["psi"] <= (C._n(cm, "phi", f"Camada {i}, φ'") or 0) or not 0 < x["Rinter"] <= 1:
            raise ErroCaso(f"Camada {i}: ψ vai de 0 a φ', e Rinter, de 0 a 1")
        extras.append(x)
    # o resto da conferência (geometria, terreno, camadas) é o do cálculo analítico. O PLAXIS não tem FS ao tombamento:
    # FS_tomb = 1 só completa a entrada do cálculo analítico, usado como comparação
    c = C.normalizar({**d, "empuxo": "ativo", "empuxo_parede": "igual", "frente": "nenhuma", "FS_tomb": 1.0,
                      "subpressao": "sim" if v["zw"] is not None else "nao"})
    c.update({k: x for k, x in v.items() if k not in c or c[k] is None})
    c["modelo_solo"], c["malha"], c["forma"] = d["modelo_solo"], d["malha"], d["forma"]
    for cm, x in zip(c["camadas"], extras):
        cm.update(x)
    if c["D"] >= c["H"]:
        raise ErroCaso("Altura de solo na frente D: tem de ser menor que a altura do muro")
    if c["zw"] is not None:
        if c["zwf"] < c["zw"]:
            raise ErroCaso("Nível d'água na frente do muro: não pode ficar mais alto que o de trás")
        if c["zwf"] < c["H"] - c["D"] - 1e-9:
            raise ErroCaso("Nível d'água na frente do muro: não pode ficar acima do terreno da frente")
        topo = min(-y for _, y in c["terreno"])
        if c["zw"] < topo - 1e-9:
            raise ErroCaso("Nível d'água atrás do muro: fica acima do terreno")
    return c
