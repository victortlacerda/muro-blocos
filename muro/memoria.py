"""Memória de cálculo do muro de blocos, no padrão ABNT (documento.py)."""
from __future__ import annotations

import time

from . import caso as C, terreno as T
from .calculo import NOMES, coef
from .croquis import br
from .documento import Documento

REFS = [
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 6118**: projeto de estruturas de concreto. Rio de Janeiro.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 11682**: estabilidade de encostas. Rio de Janeiro.",
    "EUROPEAN COMMITTEE FOR STANDARDIZATION. **EN 1996-1-1**: Eurocode 6: design of masonry structures: part 1-1. Brussels.",
    "FINE SPOL. S R.O. **GEO5 2024**: online help: program Masonry Wall. Praga. Disponível em: "
    "https://www.finesoftware.eu/help/geo5/en/program-masonry-wall-01/."]


def n(v, k=2):
    """Número para dentro de equação (vírgula decimal sem espaço)."""
    return br(v, k).replace(",", "{,}")


def _val(c, k):
    v = c[k]
    if v is None:
        return "não informado"
    return str(v) if isinstance(v, int) else br(v, 3 if k in ("e_max", "t", "h_bloco", "c_v", "c_s") else 2)



def _cunha(d, c, e):
    d.p("No método da cunha de Coulomb, a cunha é dividida em fatias verticais e, "
        "para cada profundidade, procura-se a inclinação θ da superfície de ruptura que dá o maior empuxo.")
    d.eq(r"E = \max_{\theta} \sum \left[(\Delta W + q\,\Delta x)\tan(\theta - \varphi') - "
         r"c'\,\Delta l\,\frac{\cos\varphi'}{\cos(\theta - \varphi')}\right] \frac{1}{1 + \tan\delta\,\tan(\theta - \varphi')}, \quad \sigma' = \frac{dE}{dz}")
    if c["empuxo"] == "repouso":
        d.p("O empuxo em repouso é o da cunha, sem coesão, multiplicado por K0/Ka = 1 + sen φ' de cada camada.")
    if e["Fv"]:
        d.p(f"E é a parcela horizontal, e o empuxo faz o ângulo δ = {br(e['delta'], 1)}° com a horizontal. δ é o menor de dois valores: a "
            "inclinação média do terreno em cima da cunha crítica e o que resulta do equilíbrio da terra entre o plano vertical e o plano "
            "inclinado que sai do talão para o lado do muro, com atrito φ' e na posição que dá o maior empuxo. "
            + ("O terreno desce atrás do muro, e por isso a componente vertical alivia a sapata e entra com sinal negativo. "
               if e["delta"] < 0 else "A componente vertical E tan δ entra nos pesos. ") + "Na parede, o empuxo é horizontal.")
    if e["theta"]:
        d.p(f"Na base da sapata, a superfície crítica tem θ = {br(e['theta'], 1)}°.")


def _retas(d, e):
    d.p("O paramento de cálculo é o plano inclinado que sobe do canto do talão até o muro ou o terreno, com atrito φ'. Na altura da sapata, ele é vertical e sem atrito. A terra entre "
        f"ele e o muro trabalha com o muro. O plano faz {br(e['theta'], 1)}° com a horizontal: é o plano de ruptura ativo para um terreno "
        "de inclinação única β, a da reta que vai do terreno junto ao muro até o ponto em que o raio a 45° + φ'/2, saindo do canto do "
        "talão, encontra o terreno.")
    d.p("Cada reta do terreno, prolongada até o plano, dá um diagrama de empuxo com o Ka de Coulomb da sua inclinação. Um trecho mais "
        "íngreme que o anterior entra pelo maior dos diagramas, e um menos íngreme, pelo menor.")
    d.eq(r"K_a = \frac{\cos^2(\varphi' - \alpha)}{\cos^2\alpha\,\cos(\alpha + \delta)\left[1 + \sqrt{\frac{\sin(\varphi' + \delta)\,"
         r"\sin(\varphi' - \beta)}{\cos(\alpha + \delta)\,\cos(\alpha - \beta)}}\right]^2}, \quad \delta = \varphi'")
    d.p("α é a inclinação do plano com a vertical. E é a soma das parcelas horizontais. A componente vertical entra nos pesos, já "
        "descontada a terra sobre o talão que fica do outro lado do plano. Na parede, o empuxo é horizontal.")


def montar(c, r, figs, geo=None):
    e, emp = r["est"], r["est"]["empuxo"]
    d = Documento("Memória de cálculo: muro de arrimo de blocos", c["nome"],
                  {"obra": c["nome"], "data": time.strftime("%d/%m/%Y"), "natureza": "Muro de blocos armados sobre sapata de concreto"})
    falhas = [q["nome"] for q in r["quadro"] if not q["ok"]]
    d.h(1, "Resumo")
    d.p("O muro atende a todas as verificações calculadas." if not falhas else
        "O muro NÃO atende às verificações: " + "; ".join(falhas) + ".")
    if e["ok_base"] is None:
        d.p("A capacidade de carga da fundação não foi verificada, porque o valor de R não foi informado.")
    d.tab(["Verificação", "Calculado", "Limite", "Situação"],
          [[q["nome"], br(q["valor"], 3 if q["tipo"] == "max" else 2),
            ("≥ " if q["tipo"] == "min" else "≤ ") + br(q["limite"], 3 if q["tipo"] == "max" else 2),
            "atende" if q["ok"] else "NÃO atende"] for q in r["quadro"]], titulo="Quadro de verificações")
    d.img(figs.get("secao"), "Seção do muro, empuxo e tensão na base")

    d.h(1, "Dados de entrada")
    d.tab(["Campo", "Quadro do GEO5", "Valor", "Unidade"],
          [[rot, quadro, _val(c, k), un] for k, quadro, rot, un, *_ in C.CAMPOS
           if k not in C.QUANDO or c[C.QUANDO[k][0]] in C.QUANDO[k][1]], titulo="Dados do muro")
    d.tab(["Opção", "Quadro do GEO5", "Escolha"],
          [[rot, quadro, ops[c[k]]] for k, (quadro, rot, ops) in C.OPCOES.items()], titulo="Opções de cálculo")
    d.tab(["Camada", "Espessura (m)", "γ (kN/m³)", "γsat (kN/m³)", "φ' (°)", "c' (kPa)", "E (MPa)", "ν"],
          [[cm["nome"]] + [br(cm[k]) for k in ("espessura", "gamma", "gamma_sat", "phi", "c", "E", "nu")]
           for cm in c["camadas"]], titulo="Perfil do terreno, a partir do topo do muro",
          legenda="E e ν só servem para levar o perfil ao GEO5. O cálculo do muro não depende deles.")

    d.h(1, "Empuxo de terra")
    d.p(("" if e["metodo"] == "retas" else "O empuxo é calculado no plano vertical que passa pela extremidade do talão. ") + "A terra "
        f"sobre o talão entra como peso do muro. Terreno: {T.descricao(c)}.")
    if not c["plano"]:
        o = e.get("outro")
        if o:
            d.p("Como o terreno não é horizontal, o empuxo no talão é calculado por dois métodos: a cunha de Coulomb e a envoltória das retas "
                "do terreno, que é o método do GEO5. Vale o que dá a menor folga nos fatores de segurança.")
            nomes = {"cunha": "Cunha de Coulomb", "retas": "Envoltória das retas do terreno"}
            este = {"metodo": e["metodo"], "E": emp["F"], "N": e["N"], "FS_desl": e["FS_desl"], "FS_tomb": e["FS_tomb"]}
            d.tab(["Método", "E (kN/m)", "N (kN/m)", "FS ao deslizamento", "FS ao tombamento", "Adotado"],
                  [[nomes[k["metodo"]], br(k["E"]), br(k["N"]), br(k["FS_desl"]), br(k["FS_tomb"]), "sim" if k is este else "não"]
                   for k in (este, o)], titulo="Empuxo no talão pelos dois métodos")
        if c["terreno_empuxo"] != c["terreno"]:
            d.p("O degrau do terreno não alivia o empuxo no cálculo: a outra parede pode empurrar o solo entre as duas.")
        if e["metodo"] == "retas":
            _retas(d, e)
        else:
            _cunha(d, c, e)
    elif c["empuxo"] == "ativo":
        d.eq(r"K_a = \frac{1 - \sin\varphi'}{1 + \sin\varphi'}, \quad \sigma'_a = K_a\,\sigma'_v - 2c'\sqrt{K_a} \geq 0")
    else:
        d.eq(r"K_0 = 1 - \sin\varphi', \quad \sigma'_0 = K_0\,\sigma'_v")
    d.tab(["Camada", "K"], [[cm["nome"], br(coef(cm, c["empuxo"]), 4)] for cm in c["camadas"] if cm["z1"] < c["H"] - 1e-6],
          titulo="Coeficientes de empuxo" if c["plano"] else "Coeficientes de empuxo para terreno horizontal (referência)")
    lin = c["plano"] or e["metodo"] == "retas"
    d.tab(["z topo (m)", "σ' topo (kPa)", "z base (m)", "σ' base (kPa)", "Força (kN/m)"],
          [[br(a), br(s1), br(b), br(s2), br((s1 + s2) / 2 * (b - a))] for a, s1, b, s2 in r["diagrama"][::1 if lin else 4]],
          titulo="Diagrama de empuxo até a base da sapata",
          legenda=None if lin else "a tabela mostra um a cada quatro trechos do cálculo.")
    d.eq(rf"E = {n(emp['F_solo'])} + {n(emp['F_agua'])} = {n(emp['F'])}\ \mathrm{{kN/m}}, \quad "
         rf"M_E = {n(emp['M_solo'])} + {n(emp['M_agua'])} = {n(emp['M'])}\ \mathrm{{kN \cdot m/m}}")
    d.p("Em cada soma, a primeira parcela é do solo com a sobrecarga e a segunda é da água. O momento é em relação à base da sapata.")
    d.img(figs.get("empuxos"), "Empuxo de terra e de água")

    d.h(1, "Estabilidade externa")
    d.h(2, "Pesos e momentos")
    d.tab(["Parcela", "Peso (kN/m)", "Braço até a ponta (m)", "Momento (kN·m/m)"],
          [[k, br(w), br(x, 3), br(w * x)] for k, w, x in e["pesos"]]
          + ([["Subpressão", br(-e["U"]), br(2 * c["B"] / 3, 3), br(-e["M_U"])]] if e["U"] else []),
          titulo="Cargas verticais por metro de muro")
    if e["Fv"]:
        d.p("O braço da componente vertical é o equivalente: o momento das forças no plano inclinado do talão, menos o da terra já "
            "contada, dividido pela componente. Por isso ele pode cair fora da sapata.")
    d.p("A sobrecarga sobre o talão ajuda a estabilidade, por isso não conta no tombamento nem no deslizamento.")
    if c["frente"] != "nenhuma":
        d.p(f"Resistência na frente do muro: {br(e['Pf'])} kN/m, com momento de {br(e['Mf'])} kN·m/m em relação à ponta.")
    d.h(2, "Tombamento")
    d.eq(rf"FS = \frac{{M_{{res}}}}{{M_{{tomb}}}} = \frac{{{n(e['M_res'])}}}{{{n(e['M_tomb'])}}} = {n(e['FS_tomb'])}")
    d.h(2, "Deslizamento na base")
    d.eq(r"H_{res} = N\tan\psi + a(B - 2|e|) + P_f")
    d.eq(rf"H_{{res}} = {n(e['N'])}\tan {n(c['psi'], 1)}^\circ + {n(c['a'])} \cdot {n(e['larg_desl'], 3)} + "
         rf"{n(e['Pf'])} = {n(e['H_res'])}\ \mathrm{{kN/m}}")
    d.eq(rf"FS = \frac{{H_{{res}}}}{{E}} = \frac{{{n(e['H_res'])}}}{{{n(emp['F'])}}} = {n(e['FS_desl'])}")
    if c["a"]:
        d.p("A adesão age só na largura efetiva da base, B − 2|e|, com a excentricidade sem a sobrecarga sobre o talão.")
    if c["dente"]:
        d.p("O dente da sapata entra só com o peso. A resistência extra que ele dá ao deslizamento não é contada.")
    d.h(2, "Tensão na base")
    b = e["base"]
    d.eq(rf"x = \frac{{M_{{res}} - M_{{tomb}}}}{{N}} = {n(b['x'], 3)}\ \mathrm{{m}}, \quad e = \frac{{B}}{{2}} - x = {n(b['e'], 3)}\ \mathrm{{m}}")
    d.eq(rf"\sigma = \frac{{N}}{{B - 2|e|}} = \frac{{{n(b['N'])}}}{{{n(b['larg'], 3)}}} = {n(b['sigma'])}\ \mathrm{{kPa}}")
    d.p(f"O caso mais desfavorável é {b['nome']}. A maior excentricidade relativa é e/B = {br(e['e_rel'], 3)}.")
    if e["FS_base"]:
        d.eq(rf"FS = \frac{{R}}{{\sigma}} = \frac{{{n(c['R'])}}}{{{n(b['sigma'])}}} = {n(e['FS_base'])}")

    d.h(1, "Parede de blocos")
    d.p("Cada junta horizontal é verificada à flexocompressão e ao cisalhamento pela EN 1996-1-1, que é a norma usada pelo "
        "GEO5 para a alvenaria. As seções permanecem planas, a alvenaria não resiste à tração, com deformação de até 3,5‰, e "
        "o aço alonga até 10‰. O graute conta com a mesma resistência da alvenaria. A NBR 16868-1 não foi verificada.")
    d.p("O empuxo na parede é " + ("o empuxo em repouso, K0 = 1 − sen φ', como o GEO5 considera ao dimensionar a parede."
                                   if c["empuxo_parede"] == "repouso" else "o mesmo da verificação do muro.")
        + " Ele age direto na face de trás dos blocos.")
    j = max(r["juntas"], key=lambda q: q["Md"] / q["M_Rd"])
    d.eq(rf"f_d = \frac{{f_k}}{{\gamma_M}} = \frac{{{n(c['fk'])}}}{{{n(c['gamma_M'])}}} = {n(j['fd'] / 1000)}\ \mathrm{{MPa}}, \quad "
         rf"f_{{yd}} = \frac{{{n(c['fyk'], 0)}}}{{{n(c['gamma_s'])}}} = {n(j['fyd'] / 1000, 1)}\ \mathrm{{MPa}}, \quad "
         rf"A_s = {n(j['As'] * 1e4)}\ \mathrm{{cm^2/m}}")
    d.h(2, f"Junta mais solicitada (junta {j['j']})")
    d.eq(rf"M_d = \gamma_f M = {n(c['gamma_f'])} \cdot {n(j['M'])}" + (rf" + {n(j['M2'])}" if j["M2"] else "")
         + rf" = {n(j['Md'])}\ \mathrm{{kN \cdot m/m}}, \quad N = {n(j['N'])}\ \mathrm{{kN/m}}")
    if j["dM"]:
        d.p(f"Como a parede tem duas larguras, o peso do trecho de cima e o da terra sobre o degrau somam "
            f"{br(j['dM'])} kN·m/m ao momento da junta. O alívio não é majorado.")
    if j["M2"]:
        d.p("A parcela somada é o momento de segunda ordem, porque a esbeltez passa de 12.")
    d.eq(rf"C - A_s\sigma_s = N \;\Rightarrow\; x = {n(j['x'] * 100)}\ \mathrm{{cm}}, \quad C = {n(j['C'])}\ \mathrm{{kN/m}}, \quad "
         rf"\sigma_s = {n(j['sigma_s'] / 1000, 1)}\ \mathrm{{MPa}}")
    d.eq(rf"M_{{Rd}} = C\left(\frac{{t}}{{2}} - {n(j['beta'], 3)}x\right) + A_s\sigma_s\left(d - \frac{{t}}{{2}}\right) = "
         rf"{n(j['M_Rd'])}\ \mathrm{{kN \cdot m/m}}")
    d.eq(rf"f_{{vd}} = \frac{{f_{{vk}} + 17{{,}}5\rho}}{{\gamma_M}} = \frac{{{n(c['fvk'])} + 17{{,}}5 \cdot {n(j['rho'], 4)}}}{{{n(c['gamma_M'])}}} = {n(j['fvd'] / 1000, 3)}\ \mathrm{{MPa}}")
    d.eq(rf"V_{{Rd}} = f_{{vd}}\,d = {n(j['V_Rd'])}\ \mathrm{{kN/m}} \quad (V_d = {n(j['Vd'])}\ \mathrm{{kN/m}})")
    d.tab(["Junta", "z (m)", "N (kN/m)", "Md (kN·m/m)", "MRd (kN·m/m)", "Vd (kN/m)", "VRd (kN/m)", "Situação"],
          [[q["j"], br(q["h"]), br(q["N"]), br(q["Md"]), br(q["M_Rd"]), br(q["Vd"]), br(q["V_Rd"]),
            "atende" if q["ok_M"] and q["ok_V"] else "NÃO atende"] for q in r["juntas"]],
          titulo="Verificação das juntas", legenda="a junta 1 é a primeira acima do concreto.")
    d.img(figs.get("esforcos"), "Esforços e resistências nas juntas")

    d.h(1, "Concreto armado")
    d.p("As seções são verificadas pela NBR 6118, sem estribos. Na sapata, a ponta e o talão são balanços engastados na face "
        "da parede, com a reação linear do solo. Se a resultante cai do lado do talão, a ponta é calculada com a tensão média da base, sem o alívio. O peso próprio da ponta, que alivia, não é descontado.")
    partes = ([("Arranque de concreto", r["arranque"])] if r["arranque"] else []) + \
             [(f"Sapata: {NOMES[k]}", p) for k, p in r["sapata"].items()]
    for nome, p in partes:
        d.h(2, nome)
        d.eq(rf"M_d = {n(c['gamma_f'])} \cdot {n(p['M'])} = {n(p['Md'])}\ \mathrm{{kN \cdot m/m}}, \quad "
             rf"V_d = {n(c['gamma_f'])} \cdot {n(p['V'])} = {n(p['Vd'])}\ \mathrm{{kN/m}}")
        d.eq(rf"x = 1{{,}}25\,d\left(1 - \sqrt{{1 - \frac{{2M_d}}{{0{{,}}85 f_{{cd}} d^2}}}}\right) = {n(p['x'] * 100)}\ \mathrm{{cm}}, \quad "
             rf"A_s = \frac{{M_d}}{{f_{{yd}}(d - 0{{,}}4x)}} = {n(p['As_calc'] * 1e4)}\ \mathrm{{cm^2/m}}")
        d.eq(rf"A_{{s,min}} = {n(p['As_min'] * 1e4)}\ \mathrm{{cm^2/m}}, \quad A_{{s,adotado}} = {n(p['As'] * 1e4)}\ \mathrm{{cm^2/m}}")
        d.eq(rf"V_{{Rd1}} = 0{{,}}25 f_{{ctd}}\,k\,(1{{,}}2 + 40\rho)\,d = {n(p['V_Rd'])}\ \mathrm{{kN/m}}")
        d.p("Atende." if p["ok_M"] and p["ok_V"] else "NÃO atende.")

    d.h(1, "Conferência no GEO5")
    if geo:
        d.p("O mesmo muro foi calculado no GEO5 2024 Masonry Wall, com a configuração Brasil. " + geo.get("nota", ""))
        d.tab(["Grandeza", "Cálculo manual", "GEO5", "Diferença"], geo["linhas"], titulo="Cálculo manual e GEO5 Masonry Wall")
        for a in geo.get("avisos", []):
            d.p(a)
        for k, leg in (("geometria", "Muro no GEO5, quadro Geometry"), ("verificacao", "Forças e verificação no GEO5, quadro Verification"),
                       ("parede", "Parede no GEO5, quadro Dimensioning")):
            if geo.get("fotos", {}).get(k):
                d.img(geo["fotos"][k], leg, fonte="GEO5 2024 Masonry Wall")
    else:
        d.p("Esta memória traz só o cálculo manual: a conferência no GEO5 não foi feita.")
    d.referencias(REFS)
    return d
