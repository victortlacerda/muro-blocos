"""Memória de cálculo do muro de blocos no PLAXIS 2D, no padrão ABNT (documento.py)."""
from __future__ import annotations

import time

from .. import terreno as T
from ..calculo import NOMES
from ..croquis import br
from ..documento import Documento
from ..memoria import n
from . import entrada as E
from .modelo import fases_previstas

REFS = [
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 6118**: projeto de estruturas de concreto. Rio de Janeiro.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 11682**: estabilidade de encostas. Rio de Janeiro.",
    "BENTLEY SYSTEMS. **PLAXIS 2D 2024.2**: reference manual. Exton.",
    "BENTLEY SYSTEMS. **PLAXIS 2D 2024.2**: material models manual. Exton.",
    "EUROPEAN COMMITTEE FOR STANDARDIZATION. **EN 1996-1-1**: Eurocode 6: design of masonry structures: part 1-1. Brussels."]
MOD = {"MC": "Mohr-Coulomb", "HS": "Hardening Soil"}


def _v(c, k):
    v = c.get(k)
    if v is None:
        return "não informado"
    if isinstance(v, int):
        return str(v)
    return br(v, 3 if k in ("t", "t2", "h_bloco", "c_v", "c_s", "e_max") else 2)


def _tab_quadro(d, ver, titulo):
    def lin(q):
        k = 3 if q["tipo"] == "max" else 2
        lim = "–" if q["limite"] is None else ("≥ " if q["tipo"] == "min" else "≤ ") + br(q["limite"], k)
        return [q["nome"], q["fase"], br(q["valor"], k), lim, "sem limite" if q["limite"] is None else "atende" if q["ok"] else "NÃO atende"]
    d.tab(["Verificação", "Fase", "Calculado", "Limite", "Situação"], [lin(q) for q in ver["quadro"]], titulo=titulo,
          legenda="cada linha traz o pior valor entre as fases com o aterro completo.")


def folga(r):
    """Menor folga entre as verificações com limite: decide qual modelo de solo é detalhado."""
    f = [q["valor"] / q["limite"] if q["tipo"] == "min" else q["limite"] / max(q["valor"], 1e-9)
         for q in r["ver"]["quadro"] if q["limite"]]
    return min(f, default=0)


def montar(c, caso, res, ref, figs):
    d = Documento("Memória de cálculo: muro de arrimo de blocos no PLAXIS 2D", c["nome"],
                  {"obra": c["nome"], "data": time.strftime("%d/%m/%Y"), "natureza": "Muro de blocos armados sobre sapata de concreto"})
    d.h(1, "Resumo")
    if res:
        for r in res:
            falhas = [q["nome"] for q in r["ver"]["quadro"] if not q["ok"]]
            nome = f"Com o modelo {MOD[r['modelo']]}, o"
            if falhas:
                d.p(f"{nome} muro NÃO atende às verificações: " + "; ".join(falhas) + ".")
            elif r["ver"]["ok"]:
                d.p(f"{nome} muro atende a todas as verificações calculadas.")
            else:
                d.p(f"{nome} cálculo ficou incompleto. Veja os avisos abaixo.")
            _tab_quadro(d, r["ver"], f"Quadro de verificações, {MOD[r['modelo']]}")
            for a in r["ver"]["avisos"] + [f"Resultado não lido: {x}." for x in r["res"]["faltou"]]:
                d.p("Atenção: " + a)
        if not c["R"]:
            d.p("A tensão na base não foi comparada com uma capacidade de carga, porque R não foi informada. A ruptura da fundação está no ΣMsf.")
    else:
        d.p("O modelo ainda NÃO foi calculado no PLAXIS. Esta memória traz a entrada, o modelo que será montado e o cálculo analítico de referência.")
    d.img(figs.get("modelo"), "Modelo no PLAXIS 2D: contorno completo e detalhe do muro com as interfaces")

    d.h(1, "Dados de entrada")
    usa = lambda k: k not in E.QUANDO or c[E.QUANDO[k][0]] in E.QUANDO[k][1]         # noqa: E731
    d.tab(["Campo", "Onde entra no PLAXIS", "Valor", "Unidade"], [[rot, q, _v(c, k), un] for k, q, rot, un, *_ in E.CAMPOS if usa(k)],
          titulo="Dados do muro e do modelo", legenda="as resistências, a armadura e os critérios são usados pelo programa, fora do PLAXIS.")
    d.tab(["Opção", "Escolha"], [[rot, ops[c[k]]] for k, (_, rot, ops) in E.OPCOES.items()], titulo="Opções")
    d.p(f"Terreno atrás do muro: {T.descricao(c)}.")

    d.h(1, "Modelo no PLAXIS 2D")
    d.h(2, "Geometria e malha")
    x1, y1, x2, y2 = caso["contorno"]
    d.p("Estado plano de deformação (Plane strain), com elementos de 15 nós. A origem fica no topo do muro, na vertical da ponta da sapata.")
    d.eq(rf"x_{{min}} = -{n(c['cont_lat'])}H = {n(x1)}\ \mathrm{{m}}, \quad x_{{max}} = B + {n(c['cont_lat'])}H = {n(x2)}\ \mathrm{{m}}")
    d.eq(rf"y_{{min}} = -H - {n(c['cont_fundo'])}H = {n(y1)}\ \mathrm{{m}}, \quad H = {n(c['H'])}\ \mathrm{{m}}, \quad B = {n(c['B'])}\ \mathrm{{m}}")
    d.p(f"A malha (Element distribution) é {c['malha']}, que corresponde ao fator {br(caso['malha'], 3)} do comando mesh.")
    d.h(2, "Materiais")
    d.tab(["Camada", "Cota (m)", "γunsat", "γsat", "c'ref (kPa)", "φ' (°)", "ψ (°)", "E (kPa)", "ν", "Rinter"],
          [[m["nome"], f"{br(m['y1'])} a {br(m['y2'])}", br(m["gamma"]), br(m["gamma_sat"]), br(max(m["c"], c["c_min"])), br(m["phi"], 1),
            br(m["psi"], 1), br(m["E"] * 1000, 0), br(m["nu"]), br(m["Rinter"])] for m in caso["camadas"]], titulo="Solos",
          legenda="pesos em kN/m³. A última camada vai até o fundo do modelo.")
    baixos = [m["nome"] for m in caso["camadas"] if m["c"] < c["c_min"]]
    if baixos:
        d.p(f"Entraram com a coesão mínima de {br(c['c_min'])} kPa, para o cálculo convergir: {', '.join(baixos)}. Isso aumenta um pouco a resistência.")
    if c["modelo_solo"] != "MC":
        d.p(f"No Hardening Soil, E50,ref = E, Eoed,ref = {br(c['hs_fator_Eoed'])}·E, Eur,ref = {br(c['hs_fator_Eur'])}·E, "
            f"m = {br(c['hs_m'])}, pref = {br(c['hs_pref'], 0)} kPa e νur = {br(c['hs_nu_ur'])}.")
    w = caso["muro"]
    d.tab(["Material", "Modelo", "γ (kN/m³)", "E (kPa)", "ν"],
          [["Alvenaria", "Linear elastic, Non-porous", br(w["gamma"]), br(w["E_alv"], 0), br(w["nu_alv"])],
           ["Concreto", "Linear elastic, Non-porous", br(w["gamma"]), br(w["E_conc"], 0), br(w["nu_conc"])]], titulo="Muro")
    d.h(2, "Interfaces")
    d.p("Há interface em todo o contato do muro com o solo, com Material mode Custom. Atrás e na frente do muro, ela usa o material da "
        "camada, com o Rinter da tabela. Embaixo da sapata, usa um material próprio:")
    d.eq(rf"\varphi_{{base}} = \psi = {n(c['psi'], 1)}^\circ, \quad c_{{base}} = {n(max(c['a'], c['c_min']))}\ \mathrm{{kPa}}, \quad R_{{inter}} = 1")
    if caso["apoios"]:
        d.p("A face vertical do degrau do terreno tem um Line displacement com x fixo e y livre. Ele faz o papel da outra parede, que não é modelada.")
    d.h(2, "Fases")
    d.p("O muro é construído com o terreno na cota da base da sapata, e o aterro sobe atrás dele. Um corte em terreno natural, com o "
        "alívio da escavação, não é representado.")
    d.tab(["Fase", "O que acontece"], [list(f) for f in fases_previstas(caso)], titulo="Fases do cálculo (Staged construction)")
    d.img(figs.get("fases"), "Fases do cálculo")
    if caso["cargas"]:
        d.p("A sobrecarga é vertical e vale por metro de projeção horizontal. Num trecho de terreno com inclinação β, entra na Line load:")
        d.eq(rf"q_y = -q\cos\beta, \quad q = {n(c['q'])}\ \mathrm{{kPa}}")
    if caso["agua"]:
        d.p(f"O nível d'água fica a {br(c['zw'])} m de profundidade atrás do muro e a {br(c['zwf'])} m na frente. Entre a face de trás e a ponta "
            "da sapata, a linha é reta. As poropressões são hidrostáticas a partir dela, sem cálculo de fluxo.")
    for r in res:
        if r["res"].get("sem_arco"):
            d.p(f"No modelo {r['modelo']}, o cálculo destas fases foi refeito com o Arc-length control desligado, porque o avanço da carga parou "
                f"sem o solo desabar: {', '.join(r['res']['sem_arco'])}.")

    if res:
        r = min(res, key=folga)
        _resultados(d, c, caso, r, figs, len(res) > 1)
    _comparacao(d, c, res, ref)
    d.h(1, "Limites do modelo")
    d.lista(["O PLAXIS não calcula FS ao tombamento. A excentricidade da base e o ΣMsf fazem esse papel.",
             "O empuxo não é imposto como ativo ou em repouso: ele resulta do deslocamento do muro.",
             "A parede é elástica e contínua. A fissura das juntas e a armadura ficam na verificação das seções, com os esforços do modelo.",
             "A análise é drenada. A armadura, os recalques com o tempo e o sismo não são modelados.",
             "A NBR 16868-1 não foi verificada. A alvenaria segue a EN 1996-1-1."])
    d.referencias(REFS)
    return d


def _resultados(d, c, caso, r, figs, varios):
    v, m, fs = r["ver"], r["modelo"], r["res"]["fases"]
    por = {f["nome"]: f for f in fs}
    d.h(1, "Resultados do PLAXIS")
    if varios:
        d.p(f"As seções seguintes detalham o modelo {MOD[m]}, que tem a menor folga.")
    d.h(2, "Deslocamentos")
    lin = [[f["nome"], br(f["muro"]["ux_topo"] * 1000, 1), br(f["muro"]["ux_base"] * 1000, 1), br(f["muro"]["uy_ponta"] * 1000, 1),
            br(f["muro"]["uy_talao"] * 1000, 1), br(f["muro"]["giro"] * 1000, 2)] for f in fs if f.get("muro")]
    if lin:
        d.tab(["Fase", "ux topo (mm)", "ux base (mm)", "uy ponta (mm)", "uy talão (mm)", "Giro (mrad)"], lin, titulo="Movimento do muro",
              legenda="ux negativo é para a frente do muro, e uy negativo é recalque. Giro positivo levanta o talão em relação à ponta.")
    d.img(figs.get(f"desloc_{m}"), "Deslocamento da parede e do terreno")
    for p in r["res"].get("prints", []):
        d.img(p["arquivo"], p["legenda"], fonte="PLAXIS 2D Output")
    d.h(2, "Fator de segurança global")
    if r["res"].get("FS"):
        d.p("Na fase Safety, o PLAXIS divide c' e tan φ' do solo e das interfaces por um fator crescente, até a ruptura.")
        d.eq(rf"FS = \Sigma M_{{sf}} = \frac{{\tan\varphi'}}{{\tan\varphi'_{{red}}}} = \frac{{c'}}{{c'_{{red}}}} = {n(r['res']['FS'], 3)}")
    d.img(figs.get("msf"), "Curva da fase Safety: o FS vale quando ela fica horizontal")
    mec = r["res"].get("mecanismo")
    if mec:
        d.p("No último passo, o maior incremento de deslocamento do muro dividido pelo maior do modelo mostra se a ruptura passa pelo muro:")
        d.eq(rf"\frac{{\Delta u_{{muro}}}}{{\Delta u_{{max}}}} = \frac{{{n(mec['du_muro_mm'], 3)}}}{{{n(mec['du_max_mm'], 3)}}} = {n(mec['razao'])}")
    if not v["fases"]:
        return
    pior = lambda g: min(v["fases"], key=g)                # noqa: E731
    f = pior(lambda x: x["base"]["FS_desl"])
    b = f["base"]
    d.h(1, "Base da sapata")
    d.p(f"As tensões das interfaces são integradas ao longo do contorno do muro. A fase mais desfavorável ao deslizamento é {f['fase']}.")
    d.img(figs.get(f"contato_{m}"), f"Tensão normal total nas interfaces, fase {v['fases'][-1]['fase']}")
    d.eq(rf"N' = \int\sigma'_n\,dx = {n(b['N'])}\ \mathrm{{kN/m}}, \quad U = {n(b['U'])}\ \mathrm{{kN/m}}, \quad W_{{muro}} = {n(f['W'])}\ \mathrm{{kN/m}}")
    d.eq(rf"H = E - P = {n(b['E'])} - {n(b['P'])} = {n(b['H'])}\ \mathrm{{kN/m}}")
    d.p("E é a força horizontal do aterro e da água atrás do muro, da parede até o talão. P é a reação do solo na frente.")
    d.eq(rf"x = \frac{{\int\sigma'_n\,x\,dx}}{{N'}} = {n(b['x'], 3)}\ \mathrm{{m}}, \quad e = \frac{{B}}{{2}} - x = {n(b['e'], 3)}\ \mathrm{{m}}, \quad "
         rf"\frac{{|e|}}{{B}} = {n(b['e_rel'], 3)}")
    d.eq(rf"FS_{{desl}} = \frac{{N'\tan\psi + a(B - 2|e|)}}{{H}} = \frac{{{n(b['R_h'])}}}{{{n(b['H'])}}} = {n(b['FS_desl'])}")
    if c["dente"]:
        d.p("A reação do solo no dente não é contada na resistência ao deslizamento. No ΣMsf ela está incluída.")
    g = max(v["fases"], key=lambda x: x["base"]["sigma"])
    d.eq(rf"\sigma = \frac{{N'}}{{B - 2|e|}} = {n(g['base']['sigma'])}\ \mathrm{{kPa}}"
         + (rf", \quad FS = \frac{{R}}{{\sigma}} = {n(g['base']['FS_base'])}" if c["R"] else ""))
    d.p(f"Conferência: a soma das forças lidas no contorno com o peso do muro fecha com resíduo de {br(100 * f['residuo_rel'], 1)}% da carga vertical.")

    f = max(v["fases"], key=lambda x: max(j["Md"] / j["M_Rd"] for j in x["juntas"]))
    j = max(f["juntas"], key=lambda q: q["Md"] / q["M_Rd"])
    d.h(1, "Parede de blocos")
    d.p("Em cada junta horizontal, N, V e M saem do equilíbrio do trecho de parede acima dela, com as tensões das interfaces e o peso. "
        "A seção é verificada à flexocompressão e ao cisalhamento pela EN 1996-1-1: a alvenaria não resiste à tração e deforma até 3,5‰, "
        "e o aço alonga até 10‰.")
    d.eq(rf"f_d = \frac{{f_k}}{{\gamma_M}} = {n(j['fd'] / 1000)}\ \mathrm{{MPa}}, \quad f_{{yd}} = \frac{{f_{{yk}}}}{{\gamma_s}} = "
         rf"{n(j['fyd'] / 1000, 1)}\ \mathrm{{MPa}}, \quad A_s = {n(j['As'] * 1e4)}\ \mathrm{{cm^2/m}}")
    d.h(2, f"Junta mais solicitada (junta {j['j']}, fase {f['fase']})")
    d.eq(rf"N = {n(j['N'])}\ \mathrm{{kN/m}}, \quad V = {n(j['V'])}\ \mathrm{{kN/m}}, \quad M_h = {n(j['M'])}, \quad M_v = {n(j['dM'])}\ \mathrm{{kN \cdot m/m}}")
    d.p("Mh vem das forças horizontais, e Mv, das verticais (peso e atrito na face), em relação ao eixo da junta. Quando Mv alivia, não é majorado.")
    d.eq(rf"M_d = \gamma_f M_h + {'' if j['dM'] <= 0 else chr(92) + 'gamma_f '}M_v" + (rf" + {n(j['M2'])}" if j["M2"] else "")
         + rf" = {n(j['Md'])}\ \mathrm{{kN \cdot m/m}}, \quad \gamma_f = {n(c['gamma_f'])}")
    if j["M2"]:
        d.p("A parcela somada é o momento de segunda ordem, porque a esbeltez passa de 12.")
    d.eq(rf"C - A_s\sigma_s = N \;\Rightarrow\; x = {n(j['x'] * 100)}\ \mathrm{{cm}}, \quad C = {n(j['C'])}\ \mathrm{{kN/m}}, \quad "
         rf"\sigma_s = {n(j['sigma_s'] / 1000, 1)}\ \mathrm{{MPa}}")
    d.eq(rf"M_{{Rd}} = C\left(\frac{{t}}{{2}} - {n(j['beta'], 3)}x\right) + A_s\sigma_s\left(d - \frac{{t}}{{2}}\right) = {n(j['M_Rd'])}\ \mathrm{{kN \cdot m/m}}")
    d.eq(rf"V_{{Rd}} = \frac{{f_{{vk}} + 17{{,}}5\rho}}{{\gamma_M}}\,d = {n(j['V_Rd'])}\ \mathrm{{kN/m}} \quad (V_d = {n(j['Vd'])}\ \mathrm{{kN/m}})")
    d.tab(["Junta", "y (m)", "N (kN/m)", "Md (kN·m/m)", "MRd (kN·m/m)", "Vd (kN/m)", "VRd (kN/m)", "Situação"],
          [[q["j"], br(-q["h"]), br(q["N"]), br(q["Md"]), br(q["M_Rd"]), br(q["Vd"]), br(q["V_Rd"]),
            "atende" if q["ok_M"] and q["ok_V"] else "NÃO atende"] for q in f["juntas"]], titulo="Verificação das juntas",
          legenda="a junta 1 é a primeira acima do concreto.")
    d.img(figs.get(f"esforcos_{m}"), "Esforços e resistências nas juntas")

    d.h(1, "Concreto armado")
    d.p("As seções são verificadas pela NBR 6118, sem estribos. A ponta e o talão são balanços engastados na face da parede, com as tensões "
        "lidas embaixo e em cima da sapata.")
    partes = [("Arranque de concreto", lambda x: x["arranque"])] if c["h"] > 0 else []
    partes += [(f"Sapata: {NOMES[k]}", lambda x, k=k: x["sapata"][k]) for k in v["fases"][0]["sapata"]]
    for nome, g in partes:
        f = max(v["fases"], key=lambda x: g(x)["As_nec"])       # noqa: B023
        p = g(f)
        d.h(2, nome)
        d.eq(rf"M_d = {n(p['Md'])}\ \mathrm{{kN \cdot m/m}}, \quad V_d = {n(p['Vd'])}\ \mathrm{{kN/m}} \quad (\gamma_f = {n(c['gamma_f'])})")
        d.eq(rf"x = 1{{,}}25\,d\left(1 - \sqrt{{1 - \frac{{2M_d}}{{0{{,}}85 f_{{cd}} d^2}}}}\right) = {n(p['x'] * 100)}\ \mathrm{{cm}}")
        d.eq(rf"A_s = \frac{{M_d}}{{f_{{yd}}(d - 0{{,}}4x)}} = {n(p['As_calc'] * 1e4)}\ \mathrm{{cm^2/m}}")
        d.eq(rf"A_{{s,min}} = {n(p['As_min'] * 1e4)}\ \mathrm{{cm^2/m}}, \quad A_{{s,adotado}} = {n(p['As'] * 1e4)}\ \mathrm{{cm^2/m}}")
        d.eq(rf"V_{{Rd1}} = 0{{,}}25 f_{{ctd}}\,k\,(1{{,}}2 + 40\rho)\,d = {n(p['V_Rd'])}\ \mathrm{{kN/m}}")
        d.p(f"Fase {f['fase']}. " + ("Atende." if p["ok_M"] and p["ok_V"] else "NÃO atende."))


def _comparacao(d, c, res, ref):
    d.h(1, "Comparação com o cálculo analítico")
    if "erro" in ref:
        d.p(f"O cálculo analítico não fechou para este muro: {ref['erro']}")
        return
    e, j1 = ref["est"], ref["juntas"][0]
    d.p("O cálculo analítico usa o empuxo ativo por equilíbrio-limite (Rankine com terreno horizontal, cunhas nos outros) no plano vertical da "
        "ponta do talão, sem atrito entre o solo e a parede. Serve de referência: não é esperado que os dois coincidam.")
    lin = [["FS ao deslizamento", br(e["FS_desl"])], ["Excentricidade e/B", br(e["e_rel"], 3)], ["Tensão na base (kPa)", br(e["base"]["sigma"], 1)],
           ["Força horizontal até a base (kN/m)", br(e["empuxo"]["F"])], ["Momento na junta 1, sem majorar (kN·m/m)", br(j1["M"] + j1["dM"])],
           ["Cortante na junta 1, sem majorar (kN/m)", br(j1["V"])]]
    cab = ["Grandeza", "Analítico"]
    for r in res:
        if r["ver"]["fases"]:
            f = r["ver"]["fases"][-1]
            b, j = f["base"], f["juntas"][0]
            cab.append(f"PLAXIS, {r['modelo']}")
            for q, x in zip(lin, (br(b["FS_desl"]), br(b["e_rel"], 3), br(b["sigma"], 1), br(b["H"]), br(j["M"] + j["dM"]), br(j["V"]))):
                q.append(x)
    d.tab(cab, lin, titulo="PLAXIS e cálculo analítico" if len(cab) > 2 else "Cálculo analítico de referência",
          legenda="valores do PLAXIS na última fase antes da Safety. No cálculo analítico, o FS ao deslizamento não conta a sobrecarga sobre o talão." if len(cab) > 2 else None)
