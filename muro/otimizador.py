"""Otimizador do muro de blocos: módulo opcional. O resto do programa não depende dele.

Varre as medidas e a armadura nas faixas que o usuário informou, calcula cada combinação com o mesmo cálculo manual do programa
(calculo.py) e compara as que passam em todas as verificações. O menor consumo não é tratado como o melhor: o resultado mostra a
fronteira entre consumo e folga, com três referências nela (econômica, equilibrada e conservadora), e a escolha é do usuário.

Folga de uma verificação: quanto ela passa do mínimo exigido. FS / FS mínimo − 1, ou limite / valor − 1 quando o limite é máximo.
Folga que governa: a menor entre as verificações que mudam dentro das faixas. As que dão sempre o mesmo valor não ajudam a escolher.
Consumo: custo por metro de muro, com os preços do usuário. Sem preços, um índice: a média, entre alvenaria, concreto e aço, da razão
entre o consumo da opção e o menor consumo achado entre as que passam."""
from __future__ import annotations

import itertools
import math
import re
import threading
import time

from . import calculo, geometria
from .caso import CAMPOS, FORMAS, QUANDO, ErroCaso, normalizar
from .cunha import y_terreno

ACO = 7850.0        # kg/m³ (NBR 6118, 8.3.3)
# campo -> "faixa" (mínimo, máximo e passo) ou "lista" (medidas de fabricação, uma a uma)
VARIAVEIS = {"t": "lista", "t2": "lista", "n2": "faixa", "bp": "faixa", "bt": "faixa", "hs": "faixa", "x1": "faixa", "x2": "faixa",
             "x3": "faixa", "phi_v": "lista", "s_v": "lista", "phi_s": "lista", "s_s": "lista"}
MATERIAIS = {"alvenaria": ("Alvenaria (blocos com graute)", "m³"), "concreto": ("Concreto da sapata, do dente e do arranque", "m³"),
             "aco": ("Aço das barras calculadas", "kg"), "terra": ("Terra sobre o talão", "m³")}
PRINCIPAIS = ("alvenaria", "concreto", "aco")
ROTULO = {k: (rot, un) for k, _, rot, un, *_ in CAMPOS}
SIMBOLO = {"t": "t", "t2": "t2", "n2": "fiadas t2", "bp": "v1", "bt": "v2", "hs": "xx", "x1": "x1", "x2": "x2", "x3": "x3",
           "phi_v": "ϕ vertical", "s_v": "s vertical", "phi_s": "ϕ sapata", "s_s": "s sapata", "D": "D"}
ZERO = {"bp", "bt", "x3"}


class Cancelado(Exception):
    pass


def _num(v, onde):
    try:
        x = float(str(v).strip().replace(",", "."))
    except ValueError:
        raise ErroCaso(f"Otimizador, {onde}: valor inválido ({v!r})") from None
    if not math.isfinite(x) or x < 0:
        raise ErroCaso(f"Otimizador, {onde}: não pode ser negativo")
    return x


def _vazio(v):
    return v is None or not str(v).strip()


def valores(k, f):
    """Valores a estudar do campo k. f: {"min", "max", "passo"} ou {"lista": "0,14; 0,19"}. Vazio: o campo fica fixo."""
    rot = ROTULO[k][0]
    if VARIAVEIS[k] == "lista":
        vs = sorted({_num(v, rot) for v in str(f.get("lista") or "").split(";") if v.strip()})
    elif all(_vazio(f.get(x)) for x in ("min", "max", "passo")):
        return []
    else:
        if _vazio(f.get("min")) or _vazio(f.get("max")):
            raise ErroCaso(f"Otimizador, {rot}: informe o mínimo e o máximo")
        a, b = _num(f["min"], rot), _num(f["max"], rot)
        p = 0.0 if _vazio(f.get("passo")) else _num(f["passo"], rot)
        if b < a or (b > a and p <= 0):
            raise ErroCaso(f"Otimizador, {rot}: o mínimo não pode passar do máximo, e o passo tem de ser maior que zero")
        if b > a and p < 0.001:
            raise ErroCaso(f"Otimizador, {rot}: as medidas são arredondadas ao milímetro, e o passo é menor que isso")
        vs = [round(a + i * p, 3) for i in range(int((b - a) / p + 1e-6) + 1)] if b > a else [a]
    if any(v == 0 for v in vs) and k not in ZERO:
        raise ErroCaso(f"Otimizador, {rot}: tem de ser maior que zero")
    if k == "n2" and any(v != int(v) for v in vs):
        raise ErroCaso(f"Otimizador, {rot}: use números inteiros")
    return vs


def preparar(entrada, pedido):
    """Confere o pedido. Devolve (faixas, preços ou None)."""
    forma = entrada.get("forma") or "simples"
    fx = {}
    for k in VARIAVEIS:
        vs = valores(k, (pedido.get("faixas") or {}).get(k) or {})
        if vs and k in QUANDO and forma not in QUANDO[k][1]:
            raise ErroCaso(f"Otimizador, {ROTULO[k][0]}: não existe na forma escolhida ({FORMAS.get(forma, forma)})")
        if vs:
            fx[k] = vs
    if not any(len(v) > 1 for v in fx.values()):
        raise ErroCaso("Otimizador: informe a faixa de pelo menos uma medida, com mais de um valor")
    pr = {k: _num(v, "preço, " + MATERIAIS[k][0]) for k, v in (pedido.get("precos") or {}).items() if k in MATERIAIS and not _vazio(v)}
    faltam = [MATERIAIS[k][0] for k in PRINCIPAIS if k not in pr]
    if pr and faltam:
        raise ErroCaso("Otimizador: para comparar por custo, faltam os preços de: " + "; ".join(faltam) + ". Ou deixe todos vazios")
    return fx, pr or None


def consumo(c):
    """Quantidades por metro de muro, do desenho: sem emendas, ganchos, armadura de distribuição, formas e perdas."""
    zt = c["Hb"] - (c["n2"] or 0) * c["h_bloco"]
    alv = c["t"] * zt + (c["t2"] or c["t"]) * (c["Hb"] - zt)
    conc = c["tb"] * c["h"] + c["B"] * c["hs"] + (c["x2"] or 0) * c["dente"]
    aco = 0.0
    for x1, z1, x2, z2 in geometria.barras(c):
        phi, s = (c["phi_v"], c["s_v"]) if x1 == x2 else (c["phi_s"], c["s_s"])
        aco += math.pi * (phi / 1000) ** 2 / 4 / s * math.hypot(x2 - x1, z2 - z1) * ACO
    a, n = c["tb"] - c["t"], 200
    terra = sum(max(c["Hp"] + y_terreno(c["terreno"], a + (i + .5) * c["bt"] / n), 0.0) for i in range(n)) * c["bt"] / n
    return {"alvenaria": alv, "concreto": conc, "aco": aco, "terra": terra}


def folga(q):
    """Folga relativa ao limite. None: não há solicitação nessa verificação."""
    a, b = (q["valor"], q["limite"]) if q["tipo"] == "min" else (q["limite"], q["valor"])
    return None if b <= 0 or math.isinf(a) else a / b - 1


def chave(nome):
    """Nome da verificação sem o número da junta, que muda de uma opção para outra."""
    return re.sub(r" \(junta \d+\)", "", nome)


def entrada_da_opcao(entrada, medidas):
    """A entrada com as medidas da opção. O terreno da frente fica na mesma cota quando a sapata muda de altura."""
    d = {**entrada, **medidas}
    if "hs" in medidas and entrada.get("frente", "nenhuma") != "nenhuma" and not _vazio(entrada.get("D")) and not _vazio(entrada.get("hs")):
        d["D"] = round(float(entrada["D"]) + medidas["hs"] - float(entrada["hs"]), 3)
    return d


def avaliar(entrada, medidas, memo=None):
    d = entrada_da_opcao(entrada, medidas)
    c = normalizar(d)
    c["memo"] = memo
    r = calculo.calcular(c)
    return {"medidas": {**medidas, **({"D": d["D"]} if d.get("D") != entrada.get("D") else {})}, "B": c["B"], "H": c["H"], "ok": r["ok"],
            "consumo": consumo(c), "quadro": [{**q, "valor": q["valor"] if math.isfinite(q["valor"]) else None, "chave": chave(q["nome"]),
                                               "folga": folga(q)} for q in r["quadro"]]}


def _custo(op, precos, menor):
    if precos:
        return sum(p * op["consumo"][k] for k, p in precos.items())
    ks = [k for k in PRINCIPAIS if menor[k] > 0]
    return sum(op["consumo"][k] / menor[k] for k in ks) / len(ks)


def que_mudam(ops):
    """Verificações cujo valor muda entre as opções."""
    vistos = {}
    for o in ops:
        for q in o["quadro"]:
            vistos.setdefault(q["chave"], []).append(q["folga"])
    out = []
    for k, v in vistos.items():
        n = [x for x in v if x is not None]
        if n and (len(n) < len(ops) or max(n) - min(n) > 1e-9):
            out.append(k)
    return out


def governa(op, chaves):
    """(folga, verificação) da que tem a menor folga entre as chaves; sem chaves, entre todas."""
    qs = [q for q in op["quadro"] if q["folga"] is not None and (not chaves or q["chave"] in chaves)]
    q = min(qs, key=lambda q: q["folga"])
    return q["folga"], q["chave"]


def fronteira(ops):
    """Opções em que não dá para ganhar folga sem gastar mais, nem gastar menos sem perder folga."""
    out = []
    for o in sorted(ops, key=lambda o: (o["custo"], -o["folga"])):
        if not out or o["folga"] > out[-1]["folga"] + 1e-9:
            out.append(o)
    return out


def equilibrada(fr):
    """Na fronteira, com custo e folga levados de 0 a 1 entre as duas pontas, a mais perto do ponto ideal (menor custo e maior folga).
    Precisa de pelo menos três opções: com menos, não há meio-termo."""
    if len(fr) < 3:
        return None
    c0, c1, f0, f1 = fr[0]["custo"], fr[-1]["custo"], fr[0]["folga"], fr[-1]["folga"]
    for o in fr:
        o["distancia"] = math.hypot((o["custo"] - c0) / (c1 - c0), (f1 - o["folga"]) / (f1 - f0))
    return min(fr[1:-1], key=lambda o: o["distancia"])


def buscar(entrada, pedido, avanco=lambda feitas, total, passam: None, parar=lambda: False):
    fx, precos = preparar(entrada, pedido)
    total = math.prod(len(v) for v in fx.values())
    memo, ops, reprovas, motivos, n_rep = {}, [], {}, {}, 0
    for i, vals in enumerate(itertools.product(*fx.values())):
        if parar():
            raise Cancelado()
        avanco(i, total, len(ops))
        try:
            o = avaliar(entrada, dict(zip(fx, vals)), memo)
        except (ValueError, ArithmeticError) as e:
            m = re.sub(r"\s*=?\s*\d+[.,]\d+( m\b|°)?", "", str(e))      # o mesmo motivo com outros números conta junto
            motivos[m] = motivos.get(m, 0) + 1
            continue
        if o["ok"]:
            ops.append(o)
        else:
            n_rep += 1
            for q in o["quadro"]:
                if not q["ok"]:
                    reprovas[q["chave"]] = reprovas.get(q["chave"], 0) + 1
    avanco(total, total, len(ops))
    res = {"faixas": fx, "precos": precos, "combinacoes": total, "passam": len(ops), "reprovadas": n_rep, "sem_calculo": total - len(ops) - n_rep,
           "reprovas": reprovas, "motivos": motivos, "unidade": "R$/m" if precos else "índice", "fronteira": [], "pontos": [],
           "referencias": {}, "atual": None, "erro_atual": None}
    try:
        res["atual"] = avaliar(entrada, {}, memo)
        res["atual"]["medidas"] = {k: float(entrada[k]) for k in fx if not _vazio(entrada.get(k))}
    except (ValueError, ArithmeticError) as e:
        res["erro_atual"] = str(e)
    if not ops:
        return res
    menor = {k: min(o["consumo"][k] for o in ops) for k in MATERIAIS}
    muda = que_mudam(ops)
    for o in ops + ([res["atual"]] if res["atual"] else []):
        o["custo"] = _custo(o, precos, menor)
        o["folga"], o["governa"] = governa(o, muda)
    fr = fronteira(ops)
    eq = equilibrada(fr)
    for i, o in enumerate(fr):
        # medida na ponta da faixa: uma faixa maior poderia mudar o resultado
        o["na_ponta"] = {k: "mínimo" if o["medidas"][k] == v[0] else "máximo" for k, v in fx.items()
                         if len(v) > 1 and o["medidas"][k] in (v[0], v[-1])}
        if o is eq:
            res["referencias"]["equilibrada"] = i
    res["referencias"] = {"economica": 0, **res["referencias"], "conservadora": len(fr) - 1}
    res.update(fronteira=fr, menor=menor, mudam=muda, pontos=_pontos(ops))
    return res


def _pontos(ops, n=200):
    """Custo e folga de todas as que passam, sem repetir as que cairiam no mesmo lugar do gráfico."""
    c0, f0 = min(o["custo"] for o in ops), min(o["folga"] for o in ops)
    dc, df = max(o["custo"] for o in ops) - c0 or 1, max(o["folga"] for o in ops) - f0 or 1
    return list({(round((o["custo"] - c0) / dc * n), round((o["folga"] - f0) / df * n)): (o["custo"], o["folga"]) for o in ops}.values())


# ------------------------------------------------------------------ busca em segundo plano, para a tela
class Busca:
    """Uma busca por vez, com andamento e cancelamento."""

    def __init__(self):
        self.vez = threading.Lock()
        self.estado = {"rodando": False}
        self.entrada = self.resultado = None

    def iniciar(self, entrada, pedido):
        fx, _ = preparar(entrada, pedido)
        with self.vez:
            if self.estado["rodando"]:
                raise ErroCaso("Já há uma busca em andamento")
            self.resultado, self.entrada = None, entrada
            self.estado = {"rodando": True, "feitas": 0, "total": math.prod(len(v) for v in fx.values()), "passam": 0, "inicio": time.time(),
                           "parar": False, "erro": None}
        threading.Thread(target=self._rodar, args=(entrada, pedido, self.estado), daemon=True).start()

    def _rodar(self, entrada, pedido, e):
        try:
            self.resultado = buscar(entrada, pedido, lambda i, n, p: e.update(feitas=i, total=n, passam=p), lambda: e["parar"])
        except Cancelado:
            e["erro"] = "Busca cancelada"
        except Exception as x:  # noqa: BLE001
            e["erro"] = str(x)
        finally:
            e["rodando"] = False

    def cancelar(self):
        self.estado["parar"] = True

    def ver(self):
        e = {k: v for k, v in self.estado.items() if k not in ("inicio", "parar")}
        if e["rodando"] and e["feitas"]:
            e["faltam_s"] = (time.time() - self.estado["inicio"]) / e["feitas"] * (e["total"] - e["feitas"])
        if not e["rodando"]:
            e["resultado"] = self.resultado
        return e


BUSCA = Busca()


def descrever():
    """O que a tela precisa para montar a aba."""
    return {"variaveis": [{"campo": k, "tipo": t, "rotulo": ROTULO[k][0], "un": ROTULO[k][1], "simbolo": SIMBOLO[k], "formas": QUANDO[k][1] if k in QUANDO else None}
                          for k, t in VARIAVEIS.items()],
            "materiais": [{"k": k, "rotulo": r, "un": u, "principal": k in PRINCIPAIS} for k, (r, u) in MATERIAIS.items()]}


def api(caminho, d):
    """Pedidos da tela em /api/otimizador/... Devolve o que vai em JSON."""
    if caminho == "campos":
        return descrever()
    if caminho == "estado":
        return BUSCA.ver()
    if caminho == "buscar":
        BUSCA.iniciar(d["entrada"], d)
        return {"ok": True}
    if caminho == "cancelar":
        BUSCA.cancelar()
        return {"ok": True}
    if caminho == "relatorio":
        if not (BUSCA.resultado and BUSCA.resultado["fronteira"]):
            raise ErroCaso("Otimizador: não há resultado para o relatório. Faça a busca antes")
        from . import otimizador_relatorio
        return {"pasta": otimizador_relatorio.gerar(BUSCA.entrada, BUSCA.resultado, d.get("escolhida")).name}
    raise ErroCaso("Otimizador: pedido desconhecido")
