"""Calcula no Slide real, sem abrir janela, os modelos do botão "Verificar estabilidade global" e refaz à parte o Bishop simplificado no
círculo crítico do Slide, só com o que está no arquivo. Uso: python testes/conferir_slide.py [caminho do aslidew.exe]

O aslidew.exe grava o resultado (.s01) dentro do próprio .slim e devolve código 2 mesmo quando calcula: a prova é o .s01."""
import copy, json, math, subprocess, sys, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R)); sys.stdout.reconfigure(encoding="utf-8")
import slide_global as SG  # noqa: E402
from muro import caso as C, para_slide as PS  # noqa: E402
from slide_global import abrir, arquivo as A, opcoes  # noqa: E402

BASE = C.ler(R / "exemplos/exemplo_generico.json")
FORMA = {"t2": .39, "n2": 3, "x1": .7, "x2": .3, "x3": .2}
CASOS = {
    "exemplo": ({}, {}),
    "opção equilibrada": ({"bp": .3, "bt": 1.6}, {}),
    "duas larguras, dente e água": ({"forma": "dois_dente", "zw": 1.0, **FORMA}, {"na_frente": 2.4}),
    "talude, q = 60 kPa": ({"terreno_tipo": "inclinado", "ter_s": 2.5, "q": 60}, {}),
    "talude e patamar, q = 10 kPa": ({"terreno_tipo": "sobe", "ter_d": 2, "ter_s": 2.5}, {}),
    "outra parede atrás": ({"terreno_tipo": "parede", "ter_x1": 2.5, "ter_z1": .8}, {}),
    "terreno abaixo do degrau da parede": ({"forma": "dois", "ter_h": 1.6, **FORMA}, {}),
    "solo na frente": ({"frente": "passivo", "D": .8}, {}),
}


def bishop(l, xc, yc, r, x1, x2, n=1500):
    """Bishop simplificado com as células, os materiais, o NA e as cargas do arquivo. Devolve (FS, corta o muro)."""
    e = np.linspace(x1, x2, n + 1)
    x, b = (e[1:] + e[:-1]) / 2, (x2 - x1) / n
    yb = yc - np.sqrt(r * r - (x - xc) ** 2)
    zw = np.interp(x, *zip(*l["na"])) if l["na"] else np.full(n, -1e9)
    w, c, tg, inf = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n, bool)
    for tri, s in l["celulas"]:
        lo, hi = np.full(n, np.inf), np.full(n, -np.inf)
        for (xa, ya), (xd, yd) in zip(tri, tri[1:] + tri[:1]):
            if abs(xd - xa) < 1e-12:
                continue
            k = (x >= min(xa, xd)) & (x <= max(xa, xd))
            y = ya + (x - xa) * (yd - ya) / (xd - xa)
            lo[k], hi[k] = np.minimum(lo[k], y[k]), np.maximum(hi[k], y[k])
        m = l["materiais"][s]
        gn, gs = float(m["uw"]), float(m.get("uwbwt", m["uw"]))
        a, k = np.maximum(lo, yb), hi > -np.inf
        h, sub = np.maximum(hi - a, 0), np.clip(np.minimum(hi, zw) - a, 0, None)
        w[k] += (gn * (h - sub) + gs * sub)[k]
        k &= (lo <= yb + 1e-9) & (yb <= hi + 1e-9)
        if m["type"] == "3":
            inf |= k & (yb > lo + 1e-3)
        else:
            c[k], tg[k] = float(m["c"]), math.tan(math.radians(float(m["phi"])))
    for f in l["cargas"]:
        k = (x >= f["x1"]) & (x <= f["x2"])
        w[k] += f["q"] / math.cos(math.atan2(f["y2"] - f["y1"], f["x2"] - f["x1"]))
    sen, u, F = (x - xc) / r, l["gammaw"] * np.maximum(zw - yb, 0), 1.0
    cos = np.sqrt(1 - sen ** 2)
    for _ in range(200):
        N = np.sum((c * b + np.maximum(w - u, 0) * b * tg) / (cos + sen * tg / F)) / np.sum(w * b * sen)
        if abs(N - F) < 1e-8:
            break
        F = N
    return F, bool(inf.any())


def minimos(slim):
    """{método: [xc, yc, r, x1, y1, x2, y2, FS]} (na busca não circular, só o fim da linha)."""
    with zipfile.ZipFile(slim) as z:
        s = [n for n in z.namelist() if n.lower().endswith(".s01")]
        if not s:
            raise RuntimeError("o Slide não gravou resultado")
        ls = z.read(s[0]).decode("utf-8", "replace").replace("\r\n", "\n").split("\n")
    out, i = {}, next(k for k, ln in enumerate(ls) if ln.startswith("* Global Minimum FS")) + 1
    while not ls[i].startswith("*"):
        v = []
        for p in ls[i].split():
            try:
                v.append(float(p))
            except ValueError:
                break
        nome = " ".join(ls[i].split()[len(v):]).lower()
        if v and nome:
            out[nome] = v
        i += 1
    return out


def um(t):
    nome, (muda, resp), sup, exe, dest = t
    d = {**copy.deepcopy(BASE), **muda, "nome": f"{nome} {sup}"}
    resp = {"D_frente": 0, **resp}
    falta = PS.pendencias(d, resp)
    if falta:
        raise RuntimeError(f"{nome}: {falta}")
    slim, m = SG.gerar(PS, d, opcoes.normalizar({"superficie": sup}), resp, dest)
    subprocess.run([str(exe), str(slim)], cwd=slim.parent, env=abrir.ambiente(), timeout=900, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    r = minimos(slim)
    out = {"caso": nome, "busca": sup, "arquivo": str(slim), "FS": {k: v[-1] for k, v in r.items()}}
    if sup == "circular":
        xc, yc, rr, xa, _, xb, _, fs = r["bishop simplified"]
        F, corta = bishop(A.ler(slim), xc, yc, rr, min(xa, xb), max(xa, xb))
        gr, (x0, y0, x1) = m["busca"]["grelha"], m["contorno"]
        out.update(refeito=F, corta=corta, na_borda=not (gr[0] < xc < gr[2] and gr[1] < yc < gr[3]), no_limite=yc - rr < y0 + .02 or min(xa, xb) < x0 + .02 or max(xa, xb) > x1 - .02)
    return out


if __name__ == "__main__":
    exe = Path(sys.argv[1] if len(sys.argv) > 1 else Path(opcoes.EXE).with_name("aslidew.exe"))
    dest = R / "resultados" / "conferir_slide"
    dest.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(um, [(n, v, s, exe, dest) for n, v in CASOS.items() for s in ("circular", "nao_circular")]))
    (dest / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    ruim = 0
    for c, n in zip(res[::2], res[1::2]):
        dif = 100 * (c["FS"]["bishop simplified"] / c["refeito"] - 1)
        ok = abs(dif) <= 1 and not c["corta"]
        ruim += not ok
        print(f"{'ok  ' if ok else 'ERRO'} {c['caso']:36s} Bishop Slide {c['FS']['bishop simplified']:.3f}  refeito {c['refeito']:.3f} ({dif:+.2f} %)  "
              f"Spencer {c['FS'].get('spencer', 0):.3f}  GLE {c['FS'].get('gle/morgenstern-price', 0):.3f}  | não circular: Spencer {n['FS'].get('spencer', 0):.3f}  "
              f"GLE {n['FS'].get('gle/morgenstern-price', 0):.3f}" + ("  centro na borda da grelha" if c["na_borda"] else "") + ("  círculo no limite do modelo" if c["no_limite"] else ""))
    sys.exit(bool(ruim))
