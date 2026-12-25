"""Lê no PLAXIS 2D Output os resultados de um caso calculado e grava <pasta>/resultados.json.

Por fase: tensões em cada interface do contorno do muro, deslocamento da parede e da sapata, recalque do terreno. Da Safety:
ΣMsf e a curva ΣMsf × deslocamento. Cada leitura falha sozinha, e o que faltou fica registrado."""
from __future__ import annotations

import json
import math
import os
import time

from ..cunha import y_terreno
from .api import conectar, nome_de, opcional, tentar, valor


def _lista(x):
    x = valor(x)
    if isinstance(x, str):      # elemento inativo na fase: o Output devolve texto
        raise ValueError(f"sem resultado numérico ({x[:40]!r})")
    try:
        return [float(valor(v)) for v in x]
    except TypeError:
        return [float(x)]


def ident(f):
    """O Output devolve "F07_safety [Phase_7]": tira o sufixo."""
    return str(valor(f.Identification)).split(" [")[0].strip()


def _fim(fase):
    """Último passo da fase. Pedida pela fase, a leitura devolve o passo que estiver carregado no Output, que pode ser outro."""
    ps = list(fase.Steps)
    return ps[-1] if ps else fase


class Leitor:
    def __init__(self, g_o, log):
        self.g_o, self.log, self.RT, self._tipos = g_o, log, g_o.ResultTypes, {}

    def tipo(self, grupo, *nomes):
        if (grupo, nomes) not in self._tipos:
            G = getattr(self.RT, grupo)
            self._tipos[grupo, nomes] = tentar(self.log, f"{grupo}.{nomes[0]}", *[lambda n=n: getattr(G, n) for n in nomes])
        return self._tipos[grupo, nomes]

    def solo(self, fase, *cols):
        fase = _fim(fase)
        v = [_lista(self.g_o.getresults(fase, self.tipo("Soil", k), "node")) for k in cols]
        return list(zip(*v))

    def interfaces(self, fase, caso):
        """Tensões por trecho do contorno, na ordem de caso["interfaces"]. O trecho é achado pela posição dos pontos."""
        out, fase = [None] * len(caso["interfaces"]), _fim(fase)
        T = [self.tipo("Interface", *n) for n in (("X",), ("Y",), ("InterfaceTotalNormalStress", "TotalNormalStress"),
                                                  ("InterfaceEffectiveNormalStress", "EffectiveNormalStress"),
                                                  ("InterfaceShearStress", "ShearStress"))]
        for o in self.g_o.Interfaces:
            try:
                X, Y, tot, ef, tau = (_lista(self.g_o.getresults(o, fase, t, "node")) for t in T)
            except Exception:  # noqa: BLE001 - interface inativa na fase
                continue
            k = _trecho(caso["interfaces"], X, Y)
            if k is None:
                continue
            a = caso["interfaces"][k]["a"]
            r = out[k] = out[k] or {"s": [], "tot": [], "ef": [], "tau": []}
            r["s"] += [math.dist(a, p) for p in zip(X, Y)]
            r["tot"] += [-v for v in tot]
            r["ef"] += [-v for v in ef]
            r["tau"] += tau
        return out


def _trecho(itf, X, Y, tol=1e-3):
    """Índice do trecho que contém todos os pontos. Vale o mais curto, se houver mais de um."""
    cand = []
    for k, s in enumerate(itf):
        (x1, y1), (x2, y2) = s["a"], s["b"]
        L = math.dist(s["a"], s["b"])
        tx, ty = (x2 - x1) / L, (y2 - y1) / L
        if all(abs((x - x1) * ty - (y - y1) * tx) < tol and -tol <= (x - x1) * tx + (y - y1) * ty <= L + tol for x, y in zip(X, Y)):
            cand.append((L, k))
    return min(cand)[1] if cand else None


def corpo_muro(nos, caso):
    """Movimento do muro, com nós de dentro do corpo (os da face são duplos, por causa da interface): a sapata como corpo
    rígido, por mínimos quadrados, e a parede ao longo do eixo."""
    B, H, Hp, bp, t = caso["B"], caso["H"], caso["Hp"], caso["bp"], caso["t"]
    e = 1e-3
    sap = [(x, y, ux, uy) for x, y, ux, uy, _ in nos if e < x < B - e and -H + e < y < -Hp - e]
    if len(sap) < 3:
        return None
    n = len(sap)
    xm, ym, um, vm = (sum(q[k] for q in sap) / n for k in range(4))
    den = sum((x - xm) ** 2 + (y - ym) ** 2 for x, y, _, _ in sap)
    giro = sum((x - xm) * (v - vm) - (y - ym) * (u - um) for x, y, u, v in sap) / den
    yb = -H
    par = sorted((y, ux) for x, y, ux, _, _ in nos if bp + e < x < bp + t - e and y > -caso["Hb"] + e)
    topo = [ux for x, y, ux, _, _ in nos if bp + e < x < bp + t - e and abs(y) < e]
    dentro = {}                                              # média dos nós de mesma cota
    for y, u in par:
        dentro.setdefault(round(y, 2), []).append(u)
    perfil = [(y, sum(v) / len(v)) for y, v in sorted(dentro.items())]
    return {"ux_topo": sum(topo) / len(topo) if topo else perfil[-1][1], "ux_base": um - giro * (yb - ym), "giro": giro,
            "uy_ponta": vm + giro * (0 - xm), "uy_talao": vm + giro * (B - xm), "perfil": perfil}


def terreno_atras(nos, caso):
    ter, x0 = caso["terreno"], caso["bp"] + caso["t"]
    d = {}
    for x, y, _, uy, _ in nos:
        if x > x0 + 1e-3 and abs(y - y_terreno(ter, x)) < 1e-3:
            d.setdefault(round(x, 3), []).append(uy)
    return [(x, sum(v) / len(v)) for x, v in sorted(d.items())]


def curva_msf(g_o, L, caso, log):
    """ΣMsf × deslocamento total do topo da parede, em cada passo guardado da Safety."""
    pt = (caso["bp"] + caso["t"] / 2, -caso["Hb"] / 100)
    seg = [f for f in g_o.Phases if ident(f).endswith("safety")]
    if not seg:
        return None
    utot, curva, passos = L.tipo("Soil", "Utot"), {"ponto": pt, "msf": [], "u_mm": []}, list(seg[-1].Steps)

    def ler(st):
        try:
            u = float(valor(g_o.getsingleresult(st, utot, pt)))
            msf = tentar(log, "ΣMsf do passo", lambda: float(valor(st.Reached.SumMsf)), lambda: float(valor(st.Info.SumMsf)))
        except Exception:  # noqa: BLE001 - passo não guardado
            return False
        curva["msf"].append(msf)
        curva["u_mm"].append(abs(u) * 1000)
        return True
    # o Output lista todos os passos, mas só lê os guardados. Lê cerca de 40, espaçados por igual, e sempre o último:
    # cada leitura leva mais de um segundo
    t0 = time.time()
    for st in passos[:-1:max(1, len(passos) // 40)]:
        if time.time() - t0 > 120:
            break
        ler(st)
    if passos:
        ler(passos[-1])
    return curva if curva["msf"] else None


def mecanismo(g_o, L, caso):
    """Maior incremento de deslocamento do muro e do modelo, no último passo da Safety: diz se a ruptura passa pelo muro."""
    f = [f for f in g_o.Phases if ident(f).endswith("safety")][-1]
    nos = L.solo(f, "X", "Y", "dUtot")
    bp, t = caso["bp"], caso["t"]
    muro = max(d for x, y, d in nos if bp + 1e-3 < x < bp + t - 1e-3 and y > -caso["Hp"] + 1e-3)
    x, y, d = max(nos, key=lambda q: q[2])
    return {"du_muro_mm": muro * 1000, "du_max_mm": d * 1000, "ponto_max": (x, y), "razao": muro / d if d else 0.0}


def _escala(L, plot, passo, rt, caso=None):
    """Escala de cores do valor lido neste passo. A automática guarda a de outra fase e deixa a figura em branco ou toda azul.
    Com `caso`, só o solo conta, sem os 2% de cada ponta: as tensões do concreto e dos cantos da sapata esconderiam as do aterro."""
    v = _lista(L.g_o.getresults(passo, rt, "node"))
    if caso:
        X, Y = (_lista(L.g_o.getresults(passo, L.tipo("Soil", k), "node")) for k in "XY")
        dentro = [(min(p[0] for p in q["pol"]), max(p[0] for p in q["pol"]), min(p[1] for p in q["pol"]), max(p[1] for p in q["pol"]))
                  for q in caso["pesos"]]
        v = sorted(s for x, y, s in zip(X, Y, v) if not any(a - 1e-3 < x < b + 1e-3 and c - 1e-3 < y < d + 1e-3 for a, b, c, d in dentro))
        v = v[len(v) // 50:-(len(v) // 50) or None]
    a, b = min(v), max(v)
    if a >= -1e-3 * b:                       # grandeza sem sinal: a escala parte de zero
        a = 0.0
    if b <= -1e-3 * a:
        b = 0.0
    if b > a:
        q = plot.LegendSettings
        q.Autoscale, q.MinValue, q.MaxValue = False, a, b


def exportar_prints(g_o, L, caso, pasta, log):
    """Imagens do próprio Output: malha deformada, deslocamentos, tensões e o mecanismo na Safety."""
    destino = os.path.join(pasta, "figuras")
    os.makedirs(destino, exist_ok=True)
    plot = opcional(log, "gráfico do Output", lambda: g_o.Plots[-1], lambda: list(g_o.Plots)[0])
    if plot is None:
        return []
    fases = [(ident(f), f) for f in g_o.Phases if not ident(f).lower().startswith("initial")]
    normais, seg = [x for x in fases if not x[0].endswith("safety")], [x for x in fases if x[0].endswith("safety")]
    escolha = []
    if normais:
        escolha += [(normais[len(normais) // 2], ("Utot",), "deslocamento total |u|", "u"), (normais[-1], ("Utot",), "deslocamento total |u|", "u"),
                    (normais[-1], ("Ux",), "deslocamento horizontal ux", "ux"), (normais[-1], ("SigxxE", "SigxxEff"), "tensão efetiva horizontal σ'xx (cores na faixa do solo)", "sxx")]
    if seg:
        escolha.append((seg[-1], ("dUtot", "IncrementalUtot", "Utot"), "incremento de deslocamento (mecanismo de ruptura)", "ruptura"))
    saida = []
    for (nome, f), tipos, rot, suf in escolha:
        arq = os.path.join(destino, f"plaxis_output_{nome}_{suf}.png")

        def um(f=f, tipos=tipos, arq=arq, suf=suf):
            tentar(log, "fase do gráfico", lambda: setattr(plot, "Phase", f), lambda: plot.setproperties("Phase", f))
            rt = tentar(log, "tipo de resultado", *[lambda n=n: getattr(g_o.ResultTypes.Soil, n) for n in tipos])
            tentar(log, "resultado do gráfico", lambda: setattr(plot, "ResultType", rt), lambda: plot.setproperties("ResultType", rt))
            passo = _fim(f)
            opcional(log, "passo do gráfico", lambda: setattr(plot, "Step", passo))
            opcional(log, "escala de cores", lambda: _escala(L, plot, passo, rt, caso if suf == "sxx" else None))
            tentar(log, "exportar imagem", lambda: plot.export(arq, 1600, 1000), lambda: plot.export(arq))
            if not os.path.exists(arq):
                raise RuntimeError("o Output não gravou a imagem")
            return arq
        if opcional(log, f"print {nome} {suf}", um):
            saida.append({"arquivo": arq, "legenda": f"PLAXIS 2D Output, fase {nome}: {rot}"})
    return saida


def extrair_caso(s_i, g_i, senha, pasta, host="localhost"):
    with open(os.path.join(pasta, "modelo_info.json"), encoding="utf-8") as fh:
        info = json.load(fh)
    caso, log = info["caso"], []
    saida = {"id": info["id"], "caso": caso, "FS": info.get("FS"), "t_calc_s": info.get("t_calc_s"), "sem_arco": info.get("sem_arco", []), "fases": [], "faltou": []}
    calc = [f for f in list(g_i.Phases)[1:] if str(valor(getattr(f, "CalculationResult", ""))) in ("1", "OK", "True")]
    if not calc:
        raise RuntimeError("nenhuma fase calculada neste projeto")
    porta = int(valor(tentar(log, "abrir Output", lambda: g_i.view(calc[-1]))))
    _, g_o = conectar(porta, senha, host)
    L = Leitor(g_o, log)
    for f in g_o.Phases:
        nome = ident(f)
        if nome.lower().startswith("initial") or nome.endswith("safety"):
            continue
        reg = {"nome": nome}
        for rot, fn in (("interfaces", lambda: L.interfaces(f, caso)), ("nós", lambda: L.solo(f, "X", "Y", "Ux", "Uy", "Utot"))):   # noqa: B023
            try:
                reg[rot] = fn()
            except Exception as e:  # noqa: BLE001
                saida["faltou"].append(f"{nome}, {rot}: {str(e)[:200]}")
        nos = reg.pop("nós", None)
        if nos:
            reg["muro"], reg["terreno"], reg["utot_max"] = corpo_muro(nos, caso), terreno_atras(nos, caso), max(n[4] for n in nos)
        if reg.get("interfaces") and not all(r for r, s in zip(reg["interfaces"], caso["interfaces"]) if s["papel"] == "base"):
            saida["faltou"].append(f"{nome}: alguma interface da base não foi lida")
            reg["interfaces"] = None
        saida["fases"].append(reg)
    try:
        saida["curva_msf"] = curva_msf(g_o, L, caso, log)
    except Exception as e:  # noqa: BLE001
        saida["faltou"].append(f"curva ΣMsf: {str(e)[:200]}")
    try:
        saida["mecanismo"] = mecanismo(g_o, L, caso)
    except Exception as e:  # noqa: BLE001
        saida["faltou"].append(f"mecanismo na Safety: {str(e)[:200]}")
    saida["prints"], saida["log_api"] = exportar_prints(g_o, L, caso, pasta, log), log
    with open(os.path.join(pasta, "resultados.json"), "w", encoding="utf-8") as fh:
        json.dump(saida, fh, ensure_ascii=False, indent=1)
    return saida
