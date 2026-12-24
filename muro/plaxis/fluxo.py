"""Confere a entrada, calcula no PLAXIS 2D (opcional) e grava a memória em HTML, Word e PDF."""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from .. import calculo, documento
from ..fluxo import RESULTADOS
from . import croquis, entrada as E, memoria, modelo as M, verificar


def analitico(c):
    """Cálculo por equilíbrio-limite, só para comparar com o PLAXIS. Sem ele, a memória sai do mesmo jeito."""
    try:
        return calculo.calcular(c)
    except ValueError as e:
        return {"erro": str(e)}


def conferir(entrada):
    """Resumo da entrada para a tela: as fases do modelo e o cálculo analítico de referência."""
    c = E.normalizar(entrada)
    caso = M.montar_caso(c, E.MODELOS[c["modelo_solo"]][0], "conferencia")
    r = analitico(c)
    ref = [] if "erro" in r else [["FS ao deslizamento", r["est"]["FS_desl"]], ["Excentricidade e/B", r["est"]["e_rel"]],
                                  ["Empuxo até a base (kN/m)", r["est"]["empuxo"]["F"]]]
    return {"fases": M.fases_previstas(caso), "referencia": ref, "aviso": r.get("erro"), "contorno": caso["contorno"]}


def _conectar(cx, log):
    try:       # o mplot3d deste Python entra antes: a pasta do PLAXIS traz outro mpl_toolkits
        import mpl_toolkits.mplot3d  # noqa: F401
    except ImportError:
        pass
    pasta = cx.get("python")
    if pasta and Path(pasta).exists() and pasta not in sys.path:
        sys.path.append(pasta)
    from .api import conectar, ler_senha
    senha = ler_senha(cx.get("senha"))
    log(f"Conectando no PLAXIS 2D Input (porta {cx['porta']})")
    s_i, g_i = conectar(int(cx["porta"]), senha)
    return s_i, g_i, senha


def executar(entrada, plaxis=True, conexao=None, log=print, espera=3600):
    c = E.normalizar(entrada)
    cx = {**E.CONEXAO, **{k: v for k, v in (conexao or {}).items() if v}}
    nome = re.sub(r"[^\w\-]+", "_", c["nome"]).strip("_")[:60] or "muro"
    casos = [M.montar_caso(c, m, f"muro_{m}") for m in E.MODELOS[c["modelo_solo"]]]
    dest = RESULTADOS / f"{time.strftime('%Y%m%d_%H%M%S')}_{nome}_plaxis"
    dest.mkdir(parents=True)
    (dest / "entrada.json").write_text(json.dumps(entrada, ensure_ascii=False, indent=1), encoding="utf-8")
    ref, res = analitico(c), []
    if plaxis:
        from .extrair import extrair_caso
        from .trava import trava
        with trava(espera, log):
            s_i, g_i, senha = _conectar(cx, log)
            for k in casos:
                log(f"{k['modelo_solo']}: montando o modelo e calculando {len(M.fases_previstas(k))} fases no PLAXIS")
                info = M.rodar_caso(s_i, g_i, k, str(dest))
                if not info["ok"]:
                    raise RuntimeError(f"PLAXIS, modelo {k['modelo_solo']}: {info['erro']} O modelo ficou em {info['projeto']}")
                log(f"{k['modelo_solo']}: cálculo pronto em {info['t_calc_s']:.0f} s. Lendo os resultados no Output")
                r = extrair_caso(s_i, g_i, senha, str(dest / k["id"]))
                res.append({"modelo": k["modelo_solo"], "res": r, "ver": verificar.quadro(c, r)})
    figs = croquis.todas(c, casos[0], res, dest)
    doc = memoria.montar(c, casos[0], res, ref, figs)
    arq = documento.para_html(doc, dest / "memoria.html")
    documento.para_docx(doc, dest / "memoria.docx", log=log)
    documento.para_pdf(Path(documento.para_latex(doc, dest, "memoria")), arq, log=log)
    (dest / "resultado.json").write_text(json.dumps([{"modelo": r["modelo"], **r["ver"]} for r in res], ensure_ascii=False, indent=1,
                                                    default=str), encoding="utf-8")
    log(f"Memória: {arq}")
    return {"pasta": dest, "html": arq, "resultados": res, "ok": bool(res) and all(r["ver"]["ok"] for r in res)}
