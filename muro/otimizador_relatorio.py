"""Relatório da comparação de opções do otimizador (ABNT), em HTML, Word e PDF. Faz parte do módulo opcional."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import documento, estilo_fig as EF, geometria as G
from .caso import normalizar
from .croquis import _salvar, br
from .fluxo import RESULTADOS
from .otimizador import MATERIAIS, ROTULO, SIMBOLO, entrada_da_opcao

REFS = {"economica": "Econômica", "equilibrada": "Equilibrada", "conservadora": "Conservadora"}
NOTA = {"economica": "o menor consumo entre as que passam em tudo", "equilibrada": "a mais próxima do ponto ideal, de menor consumo e maior folga",
        "conservadora": "a maior folga na verificação que governa"}


def pct(f):
    return "sem solicitação" if f is None else br(100 * f, 1) + "%"


def _medida(k, v):
    return "–" if v is None else str(int(v)) if k in ("n2", "n_fiadas") else br(v, 1 if k.startswith("phi") else 3)


def nome_curto(k):
    return re.sub(r"\s*\([^)]*\)$", "", ROTULO[k][0])


def escolhidas(res, escolhida=None):
    """[(nome, opção)]: a atual, as referências e a que o usuário marcou. Referências iguais viram uma coluna só."""
    out = [("Atual", res["atual"])] if res["atual"] else []
    por = {}
    for k, i in res["referencias"].items():
        por.setdefault(i, []).append(REFS[k])
    if escolhida is not None:
        por.setdefault(int(escolhida), []).append("Marcada")
    return out + [(" e ".join(v), res["fronteira"][i]) for i, v in sorted(por.items())]


def grafico(res, cols, arq):
    plt = EF.plt()
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.scatter([p[0] for p in res["pontos"]], [100 * p[1] for p in res["pontos"]], s=8, c="#b5b5b5", label="passam em tudo")
    ax.plot([o["custo"] for o in res["fronteira"]], [100 * o["folga"] for o in res["fronteira"]], "-o", ms=4, lw=1, c=EF.CORES[0], label="fronteira")
    for i, (nome, o) in enumerate(cols):
        ax.plot(o["custo"], 100 * o["folga"], EF.MARCAS[i], ms=9, mfc="none", mew=1.6, c=EF.CORES[i + 1], label=nome)
    ax.set_xlabel("Custo (R$/m)" if res["precos"] else "Índice de consumo")
    ax.set_ylabel("Folga que governa (%)")
    for e, casas in ((ax.xaxis, 0 if res["precos"] else 2), (ax.yaxis, 1)):
        e.set_major_formatter(lambda v, _, k=casas: br(v, k))
    ax.grid(True)
    ax.legend(fontsize=8)
    return _salvar(fig, arq)


def secoes(entrada, cols, arq):
    """Os muros lado a lado, na mesma escala, com as medidas da base."""
    plt = EF.plt()
    from matplotlib.patches import Polygon
    cs = [(n, normalizar(entrada_da_opcao(entrada, {k: v for k, v in o["medidas"].items() if k != "D"}))) for n, o in cols]
    larg, alt = max(c["B"] for _, c in cs), max(c["H"] + c["dente"] for _, c in cs)
    fig, axs = plt.subplots(1, len(cs), figsize=(8, 8 / len(cs) * (alt + .7) / (larg * 1.15)), squeeze=False)
    for ax, (n, c) in zip(axs[0], cs):
        for _, cor, p in G.muro(c):
            ax.add_patch(Polygon(p, fc=cor, ec="k", lw=.7))
        for x1, z1, x2, z2 in G.barras(c):
            ax.plot([x1, x2], [z1, z2], color=EF.AZUL, lw=1)
        zb, xs = c["H"] + c["dente"] + .1, [0, c["bp"], c["bp"] + c["tb"], c["B"]]
        for a, b in zip(xs, xs[1:]):
            if b > a:
                ax.annotate("", xy=(a, zb), xytext=(b, zb), arrowprops=dict(arrowstyle="<->", lw=.6))
        # as três medidas numa linha só: em escala, a ponta e a parede são estreitas demais para o texto
        ax.text(c["B"] / 2, zb + .08, " + ".join(br(b - a) for a, b in zip(xs, xs[1:])) + f"\nB = {br(c['B'])} m; sapata {br(c['hs'])} m",
                ha="center", va="top", fontsize=7)
        ax.set_title(n.replace(" e ", "\n"), fontsize=9)
        ax.set_xlim(-.05 * larg, 1.1 * larg)
        ax.set_ylim(alt + .6, -.1)
        ax.set_aspect("equal")
        ax.axis("off")
    return _salvar(fig, arq)


def montar(entrada, res, cols, figs):
    un = "R$/m" if res["precos"] else "índice"
    d = documento.Documento("Comparação de opções: muro de arrimo de blocos", str(entrada.get("nome") or "Muro de blocos"),
                            {"obra": str(entrada.get("nome") or "Muro de blocos"), "data": time.strftime("%d/%m/%Y"),
                             "natureza": "Estudo de opções de geometria e armadura do muro"})
    nomes = [n for n, _ in cols]
    d.h(1, "Resumo")
    d.p(f"Foram calculadas {res['combinacoes']} combinações das medidas nas faixas informadas, e {res['passam']} passam em todas as verificações. "
        "O menor consumo não é, por si, a melhor escolha: as opções abaixo mostram quanto custa cada ganho de folga.")
    campos = list(res["faixas"]) + (["D"] if any("D" in o["medidas"] for _, o in cols) else [])
    d.tab(["Medida"] + nomes, [[f"{nome_curto(k)} ({ROTULO[k][1]})"] + [_medida(k, o["medidas"].get(k, entrada.get(k))) for _, o in cols] for k in campos]
          + [["Largura da base B (m)"] + [br(o["B"]) for _, o in cols]]
          + [["Custo (R$/m)" if res["precos"] else "Índice de consumo"] + [br(o["custo"], 2 if res["precos"] else 3) for _, o in cols]]
          + [["Folga que governa"] + [pct(o["folga"]) for _, o in cols]] + [["Verificação que governa"] + [o["governa"] for _, o in cols]],
          titulo="Opções comparadas")
    if res["atual"] and not res["atual"]["ok"]:
        d.p("A solução atual não passa em todas as verificações e está na tabela só para comparação.")
    d.img(figs[0], "Opções lado a lado, na mesma escala (ponta + parede + talão, em metros)")
    d.img(figs[1], "Consumo e folga das combinações que passam em todas as verificações")

    d.h(1, "Faixas estudadas")
    d.tab(["Medida", "Unidade", "Valores"], [[nome_curto(k), ROTULO[k][1], "; ".join(_medida(k, v) for v in vs)] for k, vs in res["faixas"].items()])
    d.p("As demais medidas, o solo, as cargas e os coeficientes são os da entrada do programa. A altura da parede não varia, porque ela é o desnível a "
        "conter.")
    if "D" in campos:
        d.p("Quando a altura da sapata muda, a altura de solo na frente D muda junto, para o terreno da frente ficar na mesma cota.")
    if res["reprovas"]:
        d.tab(["Verificação", "Combinações que não atendem"], [[k, v] for k, v in sorted(res["reprovas"].items(), key=lambda x: -x[1])],
              titulo="Motivos de reprovação", legenda="Uma combinação pode não atender a mais de uma verificação.")
    if res["motivos"]:
        d.tab(["Motivo", "Combinações"], [[k, v] for k, v in res["motivos"].items()], titulo="Combinações sem cálculo possível")

    d.h(1, "Critérios de comparação")
    d.p("Folga é quanto a verificação passa do mínimo exigido. Zero por cento quer dizer que ela está exatamente no limite.")
    d.eq(r"f = \frac{FS}{FS_{min}} - 1 \quad \mathrm{ou} \quad f = \frac{limite}{valor} - 1")
    d.p("A folga que governa é a menor entre as verificações que mudam dentro das faixas. As que dão o mesmo valor em todas as opções não ajudam a "
        "escolher e ficam fora dessa conta." )
    if res["precos"]:
        d.p("O custo é a soma das quantidades por metro de muro multiplicadas pelos preços informados: "
            + "; ".join(f"{MATERIAIS[k][0].lower()}, R$ {br(p)} por {MATERIAIS[k][1]}" for k, p in res["precos"].items()) + ".")
    else:
        d.p("Sem preços informados, o consumo é comparado por um índice: a média, entre alvenaria, concreto e aço, da razão entre a quantidade da opção e "
            "a menor quantidade achada entre as que passam. O índice trata os três materiais com o mesmo peso. Com preços, a ordem pode mudar.")
        d.eq(r"I = \frac{1}{n} \sum_{i=1}^{n} \frac{q_i}{q_{i,min}}")
    d.p("A fronteira reúne as opções em que não dá para ganhar folga sem gastar mais. As referências saem dela:")
    d.lista([f"{REFS[k]}: {NOTA[k]}." for k in REFS if k in res["referencias"]])
    if "equilibrada" in res["referencias"]:
        d.p("Para a equilibrada, o consumo x e a folga f são levados de 0 a 1 entre as duas pontas da fronteira, e vale a menor distância:")
        d.eq(r"d = \sqrt{\left(\frac{x - x_{min}}{x_{max} - x_{min}}\right)^2 + \left(\frac{f_{max} - f}{f_{max} - f_{min}}\right)^2}")
        d.p("Essa distância depende das faixas estudadas: outra faixa pode mudar a equilibrada e a conservadora.")
    else:
        d.p("A fronteira tem menos de três opções, e por isso não há uma equilibrada entre as pontas.")

    d.h(1, "Consumo e folga de cada verificação")
    d.tab(["Material"] + nomes, [[f"{r} ({u}/m)"] + [br(o["consumo"][k], 1 if u == "kg" else 3) for _, o in cols] for k, (r, u) in MATERIAIS.items()],
          titulo="Consumo por metro de muro", legenda="Barras sem emendas, ganchos e armadura de distribuição. Formas e perdas não entram.")
    chaves = list(dict.fromkeys(q["chave"] for _, o in cols for q in o["quadro"]))
    por = [{q["chave"]: q for q in o["quadro"]} for _, o in cols]
    d.tab(["Verificação"] + nomes, [[k + ("" if k in res["mudam"] else " (*)")] + [pct(p[k]["folga"]) if k in p else "–" for p in por] for k in chaves],
          titulo="Folga de cada verificação",
          legenda="(*) Não muda com as faixas estudadas. Folga negativa: não atende." if set(chaves) - set(res["mudam"]) else "Folga negativa: não atende.")
    ref = res["referencias"].values()
    pontas = {k: v for i in ref for k, v in res["fronteira"][i]["na_ponta"].items()}
    if pontas:
        d.p("Em pelo menos uma das referências, estas medidas ficaram na ponta da faixa: " + "; ".join(nome_curto(k) for k in pontas)
            + ". Uma faixa maior pode dar outro resultado.")

    d.h(1, "Fronteira entre consumo e folga")
    d.tab([f"Consumo ({un})", "Folga"] + [SIMBOLO[k] + ("" if k == "n2" else f" ({ROTULO[k][1]})") for k in res["faixas"]] + ["Governa"],
          [[br(o["custo"], 2 if res["precos"] else 3), pct(o["folga"])] + [_medida(k, o["medidas"][k]) for k in res["faixas"]] + [o["governa"]]
           for o in res["fronteira"]])
    d.p("A comparação usa só o cálculo manual do programa. A opção escolhida deve seguir para a memória de cálculo completa e para a conferência. "
        "A estabilidade global não faz parte dela.")
    return d


def gerar(entrada, res, escolhida=None, log=lambda *_: None):
    nome = re.sub(r"[^\w\-]+", "_", str(entrada.get("nome") or "")).strip("_")[:60] or "muro"
    dest = RESULTADOS / f"{time.strftime('%Y%m%d_%H%M%S')}_{nome}_opcoes"
    dest.mkdir(parents=True)
    cols = escolhidas(res, escolhida)
    figs = secoes(entrada, cols, dest / "secoes.png"), grafico(res, cols, dest / "grafico.png")
    doc = montar(entrada, res, cols, figs)
    arq = documento.para_html(doc, dest / "comparacao.html")
    documento.para_docx(doc, dest / "comparacao.docx", log=log)
    documento.para_pdf(Path(documento.para_latex(doc, dest, "comparacao")), arq, log=log)
    (dest / "resultado.json").write_text(json.dumps({"entrada": entrada, "resultado": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    return dest
