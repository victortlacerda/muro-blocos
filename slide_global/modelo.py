"""Do projeto do app para o modelo do Slide. Não conhece o app: recebe o dicionário descrito em LEIA.md."""
from __future__ import annotations

import math

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from . import arquivo as A
from .arquivo import ErroSlide

FOLGA = 0.01                       # m: a linha de foco começa 1 cm abaixo do canto da base (a casa dos centímetros dos campos)


def _y(pts, x):
    """y da linha em x; em degrau vertical, o ponto mais alto."""
    ys = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if min(x0, x1) - 1e-9 <= x <= max(x0, x1) + 1e-9:
            ys += [y0, y1] if abs(x1 - x0) < 1e-9 else [y0 + (x - x0) * (y1 - y0) / (x1 - x0)]
    return max(ys) if ys else None


def contorno(d, op):
    """[xmin, ymin, xmax]: múltiplos de H, com pelo menos 1·H além do círculo crítico do cálculo manual."""
    H, sup, g = d["H"], d["superficie"], d.get("circulo")
    quebra = max([d["tras"][0]] + [x for x, _ in sup[:-1]])
    x0 = min([d["pe"][0] - op["k_frente"] * H] + ([g["x1"] - H] if g else []))
    x1 = max([quebra + op["k_tras"] * H] + ([g["x2"] + H] if g else []))
    (xa, ya), (xb, yb) = sup[-2:]
    yfim = ya + (yb - ya) * (x1 - xa) / (xb - xa)
    base = min([d["pe"][1], d["tras"][1], yfim] + [y for _, y in sup[:-1]])
    y0 = min([base - op["k_fundo"] * H] + ([g["yc"] - g["r"] - H] if g else []))
    return math.floor(x0 * 10) / 10, math.floor(y0 * 10) / 10, math.ceil(x1 * 10) / 10


def montar(d, op):
    """Tudo o que vai para o arquivo, em números: geometria, materiais, cargas, NA e busca."""
    avisos = list(d.get("avisos") or [])
    xmin, ymin, xmax = contorno(d, op)
    H = d["H"]
    sup = [tuple(p) for p in d["superficie"]]
    (xa, ya), (xb, yb) = sup[-2:]
    if xb - xa < 1e-9:
        raise ErroSlide("o último trecho do terreno não pode ser vertical")
    sup = [(xmin, sup[0][1])] + sup[:-1] + [(xmax, ya + (yb - ya) * (xmax - xa) / (xb - xa))]
    muro = [(b["material"], Polygon(b["pts"]).buffer(0)) for b in d["muro"]]
    solo = Polygon(sup + [(xmax, ymin), (xmin, ymin)])
    if not solo.is_valid:
        raise ErroSlide("a linha do terreno se cruza; confira os pontos")
    dom = unary_union([solo] + [p for _, p in muro])
    trechos = [(t["material"], Polygon(t["pts"]).buffer(0)) for t in d.get("trechos") or []]
    cams = d["camadas"]
    linhas = [LineString(p.exterior.coords) for _, p in muro]
    linhas += [LineString([(xmin, c["y_base"]), (xmax, c["y_base"])]) for c in cams[:-1] if c["y_base"] > ymin]
    linhas += [LineString(p.intersection(dom).exterior.coords) for _, p in trechos if p.intersection(dom).geom_type == "Polygon" and p.intersection(dom).area > 1e-6]
    linhas = [g for ln in linhas for g in getattr(ln.intersection(dom), "geoms", [ln.intersection(dom)]) if g.geom_type == "LineString"]

    def material_em(p):
        for lista in (muro, trechos):
            for m, pol in lista:
                if pol.buffer(1e-9).contains(p):
                    return m
        return next((c["material"] for c in cams if p.y > c["y_base"]), cams[-1]["material"])

    na = None
    if d.get("na"):
        na = [(xmin, d["na"][0][1])] + [tuple(p) for p in d["na"]] + [(xmax, d["na"][-1][1])]
        if max(y for _, y in na) <= ymin:
            avisos.append("O NA fica abaixo do fundo do modelo e não entrou.")
            na = None
        elif min(y for _, y in na) < ymin:
            avisos.append("O NA descia abaixo do fundo do modelo; esse trecho ficou no fundo.")
            na = [(x, max(y, ymin)) for x, y in na]
    if na:
        na = [p for i, p in enumerate(na) if i in (0, len(na) - 1) or not _alinhado(na[i - 1], p, na[i + 1])]
    geo = A.montar(dom, linhas, material_em, na)
    ter = geo["terreno_pts"]
    if any(b[0] < a[0] - 1e-6 for a, b in zip(ter, ter[1:])):
        avisos.append("O contorno volta para trás em algum ponto (face em balanço). Confira no Slide a linha do terreno.")
    if na and any((_y(na, x) or -1e9) > y + 1e-6 for x, y in ter if x > d["tras"][0]):
        avisos.append("O NA fica acima do terreno atrás do muro. O Slide trata esse trecho como água livre sobre o terreno.")

    usados = {r["material"] for r in geo["regioes"]}
    mats, n = {}, 0
    for k, m in d["materiais"].items():
        if k in usados:
            mats[k] = {**m, "cor": m.get("cor") or A.CORES[n % len(A.CORES)]}
            n += 1
    forcas = []
    for c in d.get("cargas") or []:
        x1, x2 = xmin if c["x1"] is None else c["x1"], xmax if c["x2"] is None else c["x2"]
        for (ax, ay), (bx, by) in zip(ter, ter[1:]):
            a, b = max(ax, x1), min(bx, x2)
            if c["q"] > 0 and b - a > 1e-6:
                y = lambda x: ay + (by - ay) * (x - ax) / (bx - ax)
                beta = math.atan2(by - ay, bx - ax)
                # Medido no Slide 6.0 real (26/12/2026): 270° é a vertical também em trecho inclinado, e a carga é por metro de trecho.
                # q é por metro na horizontal, como no cálculo manual, então entra q·cos β.
                forcas.append({"x1": round(a, 6), "y1": round(y(a), 6), "x2": round(b, 6), "y2": round(y(b), 6),
                               "ang": 270.0, "q": round(c["q"] * math.cos(beta), 6), "nome": c["nome"]})

    xt, (xr, yr) = d["pe"][0], d["tras"]
    busca = {"tipo": op["superficie"]}
    if op["superficie"] == "circular":
        g = d.get("circulo")
        gr = [xt - 1.5 * H, d["topo"], xr + 0.5 * H, max([d["topo"]] + [y for _, y in ter]) + 2 * H]
        if g:
            gr = [min(gr[0], g["xc"] - H / 2), min(gr[1], g["yc"] - H / 2), max(gr[2], g["xc"] + H / 2), max(gr[3], g["yc"] + H / 2)]
        busca.update(grelha=[*(round(v, 2) for v in gr), op["grelha_n"], op["grelha_n"]], raios=op["raios"])
        if op["passar"] == "sob o muro":
            busca["foco"] = [(xr, round(yr - FOLGA, 4)), (xr, ymin)]
    elif op["passar"] == "sob o muro":
        busca["prof_min"] = round(_y(ter, xr) - yr, 2)
    return {"nome": d["nome"], "contorno": [xmin, ymin, xmax], "geo": geo, "materiais": mats, "forcas": forcas, "busca": busca,
            "gamma_w": d["gamma_w"], "fatias": op["fatias"], "circulo": d.get("circulo"), "avisos": avisos}


def _alinhado(a, p, b):
    L = math.dist(a, b)
    return math.dist(a, p) < 1e-9 or L > 0 and abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / L < 1e-9


def gravar(m, destino):
    """Escreve o .slim, lê de volta e confere cada valor."""
    A.gravar(destino, A.escrever(m["geo"], m["materiais"], m["forcas"], m["busca"], m["gamma_w"], m["fatias"]), m["nome"])
    erros = conferir(m, A.ler(destino))
    if erros:
        raise ErroSlide("o arquivo gravado não confere com o projeto: " + "; ".join(erros))


def conferir(m, l):
    erros = []

    def igual(nome, a, b, tol=1e-6):
        a, b = [x for x in a], [x for x in b]
        if len(a) != len(b) or any(abs(x - y) > tol * max(1, abs(x)) for x, y in zip(a, b)):
            erros.append(nome)
    plano = lambda pts: [v for p in pts for v in p]
    igual("terreno", plano(m["geo"]["terreno_pts"]), plano(l["terreno"]))
    igual("contorno", plano(m["geo"]["vertices"][i - 1] for i in m["geo"]["contorno"]), plano(l["contorno"]))
    igual("NA", plano(m["geo"]["na_pts"]), plano(l["na"]))
    for i, (k, x) in enumerate(m["materiais"].items(), 1):
        lin = l["materiais"][i]
        if x.get("infinito"):
            if lin["type"] != "3" or float(lin["uw"]) != x["gamma"]:
                erros.append(f"material {x['nome']}")
            continue
        igual(f"material {x['nome']}", [x["c"], x["phi"], x["gamma"]], [float(lin[c]) for c in ("c", "phi", "uw")])
        if m["geo"]["na"] and x.get("gamma_sat"):
            igual(f"γsat de {x['nome']}", [x["gamma_sat"]], [float(lin.get("uwbwt", 0))])
        area = lambda cs, f: sum(Polygon(p).area for p, q in cs if f(q))
        igual(f"área de {x['nome']}", [sum(Polygon(r["aneis"][0], r["aneis"][1:]).area for r in m["geo"]["regioes"] if r["material"] == k)],
              [area(l["celulas"], lambda q: q == i)], 1e-5)
    igual("cargas", plano([f[c] for c in ("x1", "y1", "x2", "y2", "ang", "q")] for f in m["forcas"]),
          plano([f[c] for c in ("x1", "y1", "x2", "y2", "ang", "q")] for f in l["cargas"]))
    igual("grelha", m["busca"].get("grelha") or [], l["grelha"] or [])
    igual("linha de foco", plano(m["busca"].get("foco") or []), plano(l["foco"]))
    igual("profundidade mínima", [m["busca"].get("prof_min") or 0], [l["prof_min"] or 0])
    igual("γw", [m["gamma_w"]], [l["gammaw"]])
    return erros


def no_material(m, x, y):
    """Chave do material em um ponto do modelo (para os testes)."""
    p = Point(x, y)
    return next((r["material"] for r in m["geo"]["regioes"] if Polygon(r["aneis"][0], r["aneis"][1:]).contains(p)), None)
