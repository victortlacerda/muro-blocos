"""Escreve o arquivo .slim do Slide 6.0 (um .zip com o modelo em texto, .sli).

O formato é o já validado no Slide 6.0 real pelos apps de cortina atirantada e de estabilidade de taludes: aqui está só a parte
usada pelo botão "Verificar estabilidade global". Cada valor gravado é lido de volta e conferido antes de o arquivo sair.
"""
from __future__ import annotations

import math
import re
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

import shapely
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

BASE = Path(__file__).resolve().parent / "vazio.slim"
MALHA = 1e-4                                      # m: as coordenadas do modelo são arredondadas a 0,1 mm
EPS = 1e-6
MAX_MATERIAIS = 20                                # o modelo-base tem 20 materiais
METODOS = 511                                     # soma dos códigos dos 9 métodos do Slide 6.0
CORES = ["#BCDEBB", "#FFCE9D", "#C6D9F1", "#F2DCDB", "#E4DFEC", "#DDD9C3", "#FDE9D9", "#FFF2CC"]


class ErroSlide(ValueError):
    """Problema que impede montar o modelo; a mensagem vai para a tela."""


# ---------------------------------------------------------------------- geometria
def _k(p):
    return (round(p[0], 6) + 0.0, round(p[1], 6) + 0.0)


def _encadear(arestas):
    """Arestas soltas viram polilinhas (abertas) e laços (fechados)."""
    viz = defaultdict(set)
    for a, b in arestas:
        viz[a].add(b)
        viz[b].add(a)
    usadas, cadeias = set(), []

    def andar(a, b):
        cad = [a]
        usadas.add(frozenset((a, b)))
        while True:
            cad.append(b)
            if len(viz[b]) != 2 or b == cad[0]:
                return cad
            c = next(v for v in viz[b] if v != a)
            if frozenset((b, c)) in usadas:
                return cad
            usadas.add(frozenset((b, c)))
            a, b = b, c
    for so_pontas in (True, False):
        for v in sorted(viz):
            if not so_pontas or len(viz[v]) != 2:
                for w in sorted(viz[v]):
                    if frozenset((v, w)) not in usadas:
                        cadeias.append(andar(v, w))
    return cadeias


def _no_lado(p, a, b):
    L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    if L2 == 0:
        return False
    t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2
    return 0 < t < 1 and math.hypot(a[0] + t * (b[0] - a[0]) - p[0], a[1] + t * (b[1] - a[1]) - p[1]) <= EPS


def _aneis(pol):
    return [[_k(p) for p in anel.coords[:-1]] for anel in (pol.exterior, *pol.interiors)]


def montar(dominio, linhas, material_em, na=None):
    """dominio: Polygon; linhas: divisas dentro dele; material_em(ponto) -> chave do material; na: [(x, y)] de borda a borda."""
    if dominio.geom_type != "Polygon" or len(dominio.interiors):
        raise ErroSlide("o terreno e o muro não formam um contorno único; confira os pontos da seção e do terreno")
    traco = shapely.set_precision(unary_union([LineString(dominio.exterior.coords), *linhas]), MALHA)
    traco = unary_union(traco)
    dentro = dominio.buffer(10 * MALHA)
    regs = []
    for p in polygonize(traco):
        if p.area > 1e-9 and dentro.contains(p):
            regs.append({"material": material_em(p.representative_point()), "aneis": _aneis(p)})
    area = sum(Polygon(r["aneis"][0], r["aneis"][1:]).area for r in regs)
    if abs(area - dominio.area) > 1e-3 * dominio.area:
        raise ErroSlide(f"as regiões não cobrem o modelo ({area:.3f} de {dominio.area:.3f} m²)")
    na = [_k(p) for p in na or []]
    for p in (na[:1] + na[-1:]):                                 # as pontas do NA são vértices do contorno
        for r in regs:
            for i, anel in enumerate(r["aneis"]):
                novo = []
                for a, b in zip(anel, anel[1:] + anel[:1]):
                    novo.append(a)
                    if _no_lado(p, a, b):
                        novo.append(p)
                r["aneis"][i] = novo
    lados = defaultdict(list)
    for r in regs:
        for anel in r["aneis"]:
            for a, b in zip(anel, anel[1:] + anel[:1]):
                lados[frozenset((a, b))].append(r["material"])
    if any(len(v) > 2 for v in lados.values()):
        raise ErroSlide("há regiões sobrepostas no modelo")
    borda = _encadear([tuple(e) for e, v in lados.items() if len(v) == 1])
    if len(borda) != 1 or borda[0][0] != borda[0][-1]:
        raise ErroSlide("não consegui fechar o contorno externo do modelo")
    cont = borda[0][:-1]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(cont, cont[1:] + cont[:1])) < 0:
        cont.reverse()
    i0 = min(range(len(cont)), key=lambda i: (cont[i][1], cont[i][0]))
    cont = cont[i0:] + cont[:i0]
    vert, ind = [], {}

    def num(p):
        if p not in ind:
            vert.append(p)
            ind[p] = len(vert)
        return ind[p]
    for p in cont:
        num(p)
    for r in regs:
        for anel in r["aneis"]:
            for p in anel:
                num(p)
    cel = []
    for r in regs:
        for t in shapely.constrained_delaunay_triangles(Polygon(r["aneis"][0], r["aneis"][1:])).geoms:
            if t.area < 1e-10:
                continue
            ids = [ind.get(_k(p)) for p in orient(t, 1.0).exterior.coords[:-1]]
            if None in ids:
                raise ErroSlide("a divisão do modelo em triângulos criou um ponto novo")
            cel.append((ids, r["material"]))
    if abs(sum(Polygon([vert[i - 1] for i in ids]).area for ids, _ in cel) - area) > 1e-5 * area:
        raise ErroSlide("os triângulos não cobrem o modelo")
    xs = [p[0] for p in cont]
    xmin, xmax = min(xs), max(xs)
    esq = max((i for i, p in enumerate(cont) if abs(p[0] - xmin) < EPS), key=lambda i: cont[i][1])
    i = max((i for i, p in enumerate(cont) if abs(p[0] - xmax) < EPS), key=lambda i: cont[i][1])
    ter = [cont[i]]
    while i != esq:
        i = (i + 1) % len(cont)
        ter.append(cont[i])
    ter.reverse()
    return {"vertices": vert, "contorno": [ind[p] for p in cont], "terreno": [ind[p] for p in ter], "terreno_pts": ter, "celulas": cel,
            "divisas": [[ind[p] for p in c] for c in _encadear([tuple(e) for e, v in lados.items() if len(v) == 2 and v[0] != v[1]])],
            "na": [num(p) for p in na], "na_pts": na, "regioes": regs}


# ---------------------------------------------------------------------- texto do .sli
def fmt(v):
    v = 0.0 if abs(v) < 1e-12 else v
    s = f"{v:.15g}"
    m = re.match(r"^(.*e[+-])(\d+)$", s)
    return f"{m.group(1)}{int(m.group(2)):03d}" if m else s


def _fmt_geo(v):
    if abs(v) < 1e-12:
        return "0.000000000000000"
    d = int(math.floor(math.log10(abs(v)))) + 1
    return fmt(v) if d <= -3 else f"{v:.{max(15 - max(d, 1), 0)}f}"


def sem_acento(t, padrao):
    """O Slide 6.0 lê os nomes em ASCII."""
    t = unicodedata.normalize("NFKD", str(t).replace("ª", "a").replace("º", "o")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r'[^\w .,()/+-]', " ", t)).strip()[:40] or padrao


def _bloco(t, nome):
    m = re.search(rf"(?ms)^{re.escape(nome)}:\n(.*?)(?=^\S[^\n]*:\n|\Z)", t)
    return m.group(1) if m else ""


def _secao(t, nome, novo, proxima):
    t, n = re.subn(rf"(?ms)^{re.escape(nome)}:\n.*?(?=^{re.escape(proxima)}:)", lambda m: f"{nome}:\n{novo}\n\n", t, count=1)
    if n != 1:
        raise ErroSlide(f"o modelo-base não tem a seção '{nome}'")
    return t


def _campo(t, padrao, valor):
    t, n = re.subn(padrao, lambda m: f"{m.group(1)}{valor}", t, count=1)
    if n != 1:
        raise ErroSlide(f"o modelo-base não tem o campo {padrao}")
    return t


def escrever(geo, mats, forcas, busca, gamma_w, fatias):
    """Texto do .sli. mats: {chave: {nome, gamma, gamma_sat, c, phi | infinito, agua, cor}}, na ordem dos materiais do Slide."""
    if len(mats) > MAX_MATERIAIS:
        raise ErroSlide(f"o modelo tem {len(mats)} materiais; o arquivo aceita {MAX_MATERIAIS}")
    slot = {k: i for i, k in enumerate(mats, 1)}
    with zipfile.ZipFile(BASE) as z:
        t = z.read(next(n for n in z.namelist() if n.endswith(".sli"))).decode("utf-8").replace("\r\n", "\n")
    circ = busca["tipo"] == "circular"
    t = _campo(t, r"(?m)^(  mode: )\d+", 0 if circ else 1)
    t = _campo(t, r"(?m)^(  circularsearch: )\d+", 0)                         # Grid Search
    t = _campo(t, r"(?m)^(  search: )\d+", 0 if circ else 1)                  # Path Search
    t = _campo(t, r"(?m)^(  direction: ).*$", "right to left")
    t = _campo(t, r"(?m)^(  methods: )\d+", METODOS)
    t = _campo(t, r"(?m)^(  gammaw: )\S+", fmt(gamma_w))
    for b in ("noncircular analysis", "circular analysis"):
        t = _campo(t, rf"(?m)(^{b}:\n  slices: )\d+", fatias)
    t = re.sub(r"(?ms)^side force function:\n.*?\n\n", "", t)                 # GLE/Morgenstern-Price com half-sine
    t = t.replace("\n\nmaterial types:\n", "\n\nside force function:\n  type: half_sine\n\nmaterial types:\n", 1)

    for k, m in mats.items():
        n = slot[k]
        if m.get("infinito"):
            lin = f"  soil{n} = type: 3 uw: {fmt(m['gamma'])} withru: 0"
        else:
            sat = f" uwbwt: {fmt(m['gamma_sat'])}" if geo["na"] and m.get("gamma_sat") else ""
            lin = (f"  soil{n} = type: 0 water: 1 wtable: {1 if geo['na'] and m.get('agua', True) else 0} c: {fmt(m['c'])} phi: {fmt(m['phi'])} "
                   f"uw: {fmt(m['gamma'])}{sat} hutype: 0 withru: 0")
        t, a = re.subn(rf"(?m)^  soil{n} = type:.*$", lambda _: lin, t, count=1)
        r, g, b = (int(m["cor"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        nome = sem_acento(m["nome"], f"Material {n}")
        t, c = re.subn(rf"(?m)^  Material {n}    red: .*? hatch: (\S+)$", lambda x: f"  {nome}    red: {r}  green: {g}  blue: {b} hatch: {x.group(1)}", t, count=1)
        if a != 1 or c != 1:
            raise ErroSlide(f"o modelo-base não tem o material {n}")

    lista = lambda ids: "vertices: [" + ",".join(map(str, ids)) + "]"
    t = _secao(t, "vertices", "\n".join(f"  {i} x: {fmt(x)}  y: {fmt(y)}" for i, (x, y) in enumerate(geo["vertices"], 1)), "cells")
    t = _secao(t, "cells", "\n".join(f"  {i}  {lista(ids)} material: soil{slot[m]}" for i, (ids, m) in enumerate(geo["celulas"], 1)), "anchors")
    t = _secao(t, "water table", "  " + lista(geo["na"]) if geo["na"] else "", "drawdown line")
    t = _secao(t, "slope", "  1  " + lista(geo["terreno"]), "exterior")
    t = _secao(t, "exterior", "  1  " + lista(geo["contorno"]), "forces")
    if forcas:
        L = [f"  {i} type: 0 x1: {fmt(f['x1'])} y1: {fmt(f['y1'])} x2: {fmt(f['x2'])} y2: {fmt(f['y2'])} angle: {fmt(f['ang'])} load: {fmt(f['q'])} "
             f"load2: {fmt(f['q'])} stage2: 0 design_standard_option: 0" for i, f in enumerate(forcas, 1)]
        L += ["", "dist load group:", f"  num: {len(forcas)}"]
        for i, f in enumerate(forcas):
            L += [f"  begin: {i}   end: {i}", "  orient: 4   angle: 0   flip: 0", "  type: 0   params: 1", f"    {fmt(f['q'])}"]
        L += ["", "stats params loads:", f"  num_loads: {len(forcas)}"]
        for i in range(len(forcas)):
            L += [f"  begin: {i}   end: {i}   num: 1", "    2 0 0 0  is_on: 0"]
        t = _secao(t, "forces", "\n".join(L), "noncircular analysis")

    foco = busca.get("foco")
    if foco:
        (x1, y1), (x2, y2) = foco
        t = _secao(t, "search focus", f"  type: line  tangent: no\n  1 x: {fmt(x1)} y: {fmt(y1)}\n  2 x: {fmt(x2)} y: {fmt(y2)}", "slope limits")
    (x1, y1), (x2, y2) = geo["terreno_pts"][0], geo["terreno_pts"][-1]
    t = _secao(t, "slope limits", f"  x1: {fmt(x1)} y1: {fmt(y1)} x2: {fmt(x2)} y2: {fmt(y2)}", "grids")
    if circ:
        g = busca["grelha"]
        t = _secao(t, "grids", f"  1: x1: {fmt(g[0])} y1: {fmt(g[1])}  x2: {fmt(g[2])} y2: {fmt(g[3])}  nx: {g[4]} ny: {g[5]}", "centers")
        t = _campo(t, r"(?m)(^grid search:\n  rinc: )\d+", busca["raios"])
    else:
        t = _campo(t, r"(?m)(^path search:\n(?:  .*\n)*?  optimize: )\d+", 1)
        if busca.get("prof_min"):
            t = _campo(t, r"(?m)(^path search:\n  [^\n]*\n)", f"  depth: {fmt(busca['prof_min'])}\n")

    def linha(tipo, fim, i):
        x, y = geo["vertices"][i - 1]
        return f"         {tipo}                {fim}        {_fmt_geo(x)},{_fmt_geo(y)}           0              0          1"
    L = [linha(tp, int(j == len(cad) - 1), i) for tp, cads in ((0, [geo["contorno"]]), (3, geo["divisas"])) for cad in cads for j, i in enumerate(cad)]
    t, n = re.subn(r"(?ms)^geometry info:\n.*\Z", lambda m: (
        "geometry info:\n#0:External boundary  1:Excavation  2:Joint  3:Material  4:Stage\n"
        "#  Material Type    End Flag        Vertex (x,y)        Disc (x,y)       A.B.I    Visible\n"
        "# ----------------------------------------------------------------------------------------------\n" + "\n".join(L) + "\n"), t, count=1)
    if n != 1:
        raise ErroSlide("o modelo-base não tem 'geometry info'")
    return t


def ler(caminho):
    """Lê de volta um .slim: geometria, materiais, NA, cargas e busca (para conferir e para os testes)."""
    with zipfile.ZipFile(caminho) as z:
        t = z.read(next(n for n in z.namelist() if n.endswith(".sli"))).decode("utf-8").replace("\r\n", "\n")
    v = {int(a): (float(x), float(y)) for a, x, y in re.findall(r"(?m)^\s*(\d+) x: (\S+)\s+y: (\S+)$", _bloco(t, "vertices"))}

    def lista(nome):
        m = re.search(r"vertices: \[([\d,]+)\]", _bloco(t, nome))
        return [v[int(i)] for i in m.group(1).split(",")] if m else []
    mats = {int(n): dict(re.findall(r"(\w+): (\S+)", r)) for n, r in re.findall(r"(?m)^  soil(\d+) = (.*)$", _bloco(t, "material types"))}
    num = lambda s: [float(x) for x in s]
    g = re.search(r"x1: (\S+) y1: (\S+)\s+x2: (\S+) y2: (\S+)\s+nx: (\d+) ny: (\d+)", _bloco(t, "grids"))
    f = re.findall(r"(?m)^  [12] x: (\S+) y: (\S+)$", _bloco(t, "search focus"))
    return {"contorno": lista("exterior"), "terreno": lista("slope"), "na": lista("water table"), "materiais": mats,
            "nomes": [n for n in re.findall(r"(?m)^  (.+?)    red: ", _bloco(t, "material properties"))],
            "celulas": [([v[int(i)] for i in ids.split(",")], int(s)) for ids, s in re.findall(r"vertices: \[([\d,]+)\] material: soil(\d+)", _bloco(t, "cells"))],
            "cargas": [dict(zip(("x1", "y1", "x2", "y2", "ang", "q"), num(m))) for m in
                       re.findall(r"(?m)^  \d+ type: 0 x1: (\S+) y1: (\S+) x2: (\S+) y2: (\S+) angle: (\S+) load: (\S+)", _bloco(t, "forces"))],
            "grelha": num(g.groups()) if g else None, "foco": [tuple(num(p)) for p in f],
            "gammaw": float(re.search(r"(?m)^  gammaw: (\S+)", t).group(1)), "modo": int(re.search(r"(?m)^  mode: (\d+)", t).group(1)),
            "prof_min": next(iter(num(re.findall(r"(?m)^  depth: (\S+)", _bloco(t, "path search")))), None),
            "metodos": int(re.search(r"(?m)^  methods: (\d+)", t).group(1))}


def gravar(destino, sli, titulo):
    """Cabeçalhos .zip novos: o Slide recusa o arquivo se eles forem copiados do modelo-base."""
    destino = Path(destino)
    with zipfile.ZipFile(BASE) as z:
        membros = {Path(n).suffix: z.read(n) for n in z.namelist()}
    nl = "\r\n" if b"\r\n" in membros[".sli"] else "\n"
    membros[".sli"] = sli.replace("\n", nl).encode("utf-8")
    membros[".sltm"] = re.sub(rb'(project_title: )"[^"]*"', lambda m: m.group(1) + b'"' + sem_acento(titulo, "Estabilidade global").encode() + b'"', membros[".sltm"])
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for ext, d in membros.items():
            z.writestr(destino.stem + ext, d)
