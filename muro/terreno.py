"""Terreno atrás do muro: as formas do quadro Terrain do GEO5, na ordem das figuras, com os mesmos campos.

x a partir da face de trás do topo do muro, para dentro do aterro; y para cima a partir do topo do muro. Depois do
último ponto o terreno segue horizontal (menos no inclinado sem fim). Dois pontos com o mesmo x são um degrau.
As figuras estão em interface/terrenos.js, com os mesmos pontos."""
from __future__ import annotations

# tipo: (descrição, campos)
TIPOS = {
    "plano": ("horizontal", ()),
    "inclinado": ("inclinado sem fim", ("ter_s",)),
    "sobe": ("talude subindo e depois horizontal", ("ter_d", "ter_s")),
    "desce": ("talude descendo e depois horizontal", ("ter_d", "ter_s")),
    "plano_sobe": ("horizontal, talude subindo e horizontal", ("ter_x1", "ter_x2", "ter_z1")),
    "sobe_desce": ("horizontal, talude subindo, horizontal, talude descendo e horizontal",
                   ("ter_x1", "ter_x2", "ter_x3", "ter_x4", "ter_z1", "ter_z2")),
    "berma": ("horizontal e dois taludes subindo, com berma entre eles", ("ter_x1", "ter_x2", "ter_x3", "ter_x4", "ter_z1", "ter_z2")),
    "plano_desce": ("horizontal, talude descendo e horizontal", ("ter_x1", "ter_x2", "ter_z1")),
    "parede": ("horizontal com outra parede atrás", ("ter_x1", "ter_z1")),
    "sobe_parede": ("horizontal, talude subindo, horizontal e outra parede atrás", ("ter_x1", "ter_x2", "ter_x3", "ter_z1", "ter_z2")),
    "pontos": ("por pontos", ("terreno_pts",)),
}
PLANO, PONTOS = "plano", "pontos"
CAMPOS = [("ter_h", "Terreno abaixo do topo do muro h", "m", "Zero ou vazio: o terreno começa no topo do muro."),
          ("ter_d", "Comprimento do talude d", "m", "Medido na horizontal."),
          ("ter_s", "Inclinação do talude 1 : s", "–", "Distância horizontal para cada 1 m de altura."),
          ("ter_x1", "Trecho horizontal até o talude ou a parede x1", "m", "Zero: o talude começa no muro."),
          ("ter_x2", "Comprimento do primeiro talude x2", "m", "Medido na horizontal."),
          ("ter_x3", "Trecho horizontal depois do talude x3", "m", "Medido na horizontal."),
          ("ter_x4", "Comprimento do segundo talude x4", "m", "Medido na horizontal."),
          ("ter_z1", "Desnível do primeiro talude ou degrau z1", "m", "Diferença de cota."),
          ("ter_z2", "Desnível do segundo talude ou degrau z2", "m", "Diferença de cota.")]


def usa(campo):
    return [t for t, (_, cs) in TIPOS.items() if campo in cs]


def pontos_texto(txt):
    """'2 0; 5 1,5; 8 1,5' → [(2, 0), (5, 1.5), (8, 1.5)]"""
    out = []
    for par in str(txt or "").split(";"):
        v = par.replace(",", ".").split()
        if not v:
            continue
        try:
            x, y = map(float, v)
        except ValueError:
            raise ValueError(f"Pontos do terreno: em {par.strip()!r}, escreva a distância e a cota separadas por espaço") from None
        out.append((x, y))
    if not out:
        raise ValueError("Pontos do terreno: informe pelo menos um ponto")
    if any(b[0] < a[0] for a, b in zip([(0, 0)] + out, out)):
        raise ValueError("Pontos do terreno: as distâncias começam na face de trás do muro e não podem diminuir")
    return out


def perfil(p, xmax):
    """[(x, y)] do muro até xmax."""
    t, h = p["terreno_tipo"], p.get("ter_h") or 0.0
    g = lambda k: p["ter_" + k]     # noqa: E731
    pts, fim = [(0.0, 0.0)], 0.0
    if t == "inclinado":
        fim = 1 / g("s")
    elif t in ("sobe", "desce"):
        pts.append((g("d"), g("d") / g("s") * (1 if t == "sobe" else -1)))
    elif t == PONTOS:
        pts += [(x, y + h) for x, y in pontos_texto(p["terreno_pts"])]      # cotas dadas a partir do topo do muro
    elif t != PLANO:
        pts.append((g("x1"), 0.0))
        if t == "parede":
            pts.append((g("x1"), -g("z1")))
        else:
            pts.append((pts[-1][0] + g("x2"), g("z1") * (-1 if t == "plano_desce" else 1)))
        if t in ("sobe_desce", "berma", "sobe_parede"):
            x, y = pts[-1]
            pts.append((x + g("x3"), y))
            pts.append((x + g("x3") + (0 if t == "sobe_parede" else g("x4")), y + g("z2") * (1 if t == "berma" else -1)))
    out = []
    for x, y in pts:
        q = (round(x, 6), round(y - h, 6))
        if not out or q != out[-1]:
            out.append(q)
    x, y = out[-1]
    xmax = max(xmax, x + 1)
    return out + [(xmax, round(y + fim * (xmax - x), 6))]


def sem_degraus(pts):
    """Terreno para o empuxo: num degrau que desce (outra parede atrás), o alívio não é contado e o terreno segue na
    cota de cima. A outra parede pode empurrar o solo entre as duas, e contar o alívio seria contra a segurança."""
    out, piso = [pts[0]], None
    for a, b in zip(pts, pts[1:]):
        if b[0] == a[0] and b[1] < a[1]:
            piso = out[-1][1]
        y = b[1] if piso is None else max(b[1], piso)
        if (b[0], y) != out[-1]:
            out.append((b[0], y))
    return out


def descricao(p):
    b = lambda v: f"{v:.2f}".replace(".", ",")      # noqa: E731
    t = p["terreno_tipo"]
    nome, cs = TIPOS[t]
    if t == PONTOS:
        val = " (" + "; ".join(f"x = {b(x)} m, cota {b(y)} m" for x, y in pontos_texto(p["terreno_pts"])) + ")"
    else:
        val = " (" + "; ".join(f"1 : {b(p[k])}" if k == "ter_s" else f"{k[4:]} = {b(p[k])} m" for k in cs) + ")" if cs else ""
    return nome + val + (f", começando {b(p['ter_h'])} m abaixo do topo do muro" if p.get("ter_h") else "")
