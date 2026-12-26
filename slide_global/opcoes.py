"""Campos da janela "Verificar estabilidade global": nome no Slide, explicação e valor inicial."""
from __future__ import annotations

import math

from .arquivo import ErroSlide

EXE = r"C:\Users\User\Desktop\Slide\Slide.exe"
CAMPOS = [
    {"id": "superficie", "grupo": "Busca", "rotulo": "Forma da superfície (Surface Type)", "tipo": "opcao", "padrao": "circular",
     "opcoes": [["circular", "circular (Grid Search)"], ["nao_circular", "não circular (Path Search + Optimize)"]],
     "dica": "Bishop simplificado e Fellenius só valem para a superfície circular. Na não circular, use Spencer ou GLE/Morgenstern-Price."},
    {"id": "passar", "grupo": "Busca", "rotulo": "Superfícies analisadas (Focus Search)", "tipo": "opcao", "padrao": "sob o muro",
     "opcoes": [["sob o muro", "só as que passam por baixo do muro"], ["todas", "todas, inclusive rupturas locais do terreno"]],
     "dica": "Estabilidade global é a do conjunto muro e solo. Circular: toda superfície cruza a linha vertical (Focus: Line) que desce do canto de trás da "
             "base até o fundo do modelo. Não circular: o Slide não usa essa linha; entra a profundidade mínima (Minimum Depth) igual à altura de solo sobre esse canto."},
    {"id": "grelha_n", "grupo": "Busca", "rotulo": "Intervalos da grelha de centros (Grid Spacing)", "tipo": "int", "min": 5, "max": 100, "padrao": 20, "se": "circular",
     "dica": "Grelha de 1,5·H à frente da base até 0,5·H atrás dela, e do topo do muro até 2·H acima do ponto mais alto do terreno. Ela cresce se o centro do "
             "círculo crítico do cálculo manual ficar a menos de 0,5·H da borda."},
    {"id": "raios", "grupo": "Busca", "rotulo": "Raios por centro (Radius Increment)", "tipo": "int", "min": 3, "max": 100, "padrao": 10, "se": "circular",
     "dica": "10 é o valor inicial do Slide."},
    {"id": "fatias", "grupo": "Busca", "rotulo": "Número de fatias (Slices)", "tipo": "int", "min": 10, "max": 200, "padrao": 25, "dica": "25 é o valor inicial do Slide."},
    {"id": "k_frente", "grupo": "Contorno do modelo (External Boundary)", "rotulo": "À frente da base (× H)", "tipo": "num", "min": 0.5, "max": 10, "padrao": 2.0,
     "dica": "H é a altura do muro, da base ao topo. O contorno aumenta sozinho se o círculo crítico do cálculo manual chegar a menos de 1·H dele."},
    {"id": "k_tras", "grupo": "Contorno do modelo (External Boundary)", "rotulo": "Atrás da última quebra do terreno (× H)", "tipo": "num", "min": 0.5, "max": 10, "padrao": 2.0,
     "dica": "Contado da base, se o terreno não tem quebra."},
    {"id": "k_fundo", "grupo": "Contorno do modelo (External Boundary)", "rotulo": "Abaixo da base (× H)", "tipo": "num", "min": 0.2, "max": 10, "padrao": 1.0,
     "dica": "Se a superfície crítica do Slide encostar no fundo ou na lateral, aumente e gere de novo."},
    {"id": "exe", "grupo": "Programa", "rotulo": "Slide.exe que será aberto", "tipo": "txt", "padrao": EXE, "dica": "O modelo abre neste programa, pronto para calcular (Compute)."},
]


def normalizar(op, extras=()):
    """Completa e confere as opções. extras: campos próprios do app."""
    op, out = op or {}, {}
    for c in [*extras, *CAMPOS]:
        v = op.get(c["id"])
        if v in (None, ""):
            v = c["padrao"]
        if c["tipo"] == "opcao":
            if v not in [o[0] for o in c["opcoes"]]:
                raise ErroSlide(f"{c['rotulo']}: opção desconhecida")
        elif c["tipo"] in ("num", "int"):
            v = numero(v, c["rotulo"])
            if not c["min"] <= v <= c["max"]:
                raise ErroSlide(f"{c['rotulo']}: use um valor de {c['min']:g} a {c['max']:g}")
            v = int(round(v)) if c["tipo"] == "int" else v
        out[c["id"]] = v
    return out


def numero(v, rotulo):
    try:
        v = float(str(v).replace(",", "."))
    except ValueError:
        v = math.nan
    if not math.isfinite(v):
        raise ErroSlide(f"{rotulo}: escreva um número")
    return v
