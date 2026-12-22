"""Roda o cálculo manual, a conferência no GEO5 (opcional) e grava a memória em HTML, Word e PDF."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import calculo, caso, croquis, documento, memoria

RAIZ = Path(__file__).resolve().parent.parent
RESULTADOS = RAIZ / "resultados"


def executar(entrada, geo5=True, pasta_exe=None, log=print):
    c = caso.normalizar(entrada)
    r = calculo.calcular(c)
    nome = re.sub(r"[^\w\-]+", "_", c["nome"]).strip("_")[:60] or "muro"
    dest = RESULTADOS / f"{time.strftime('%Y%m%d_%H%M%S')}_{nome}"
    dest.mkdir(parents=True)
    (dest / "entrada.json").write_text(json.dumps(entrada, ensure_ascii=False, indent=1), encoding="utf-8")
    log("Cálculo manual pronto")
    geo = None
    if geo5:
        from .geo5 import masonry
        geo = masonry.conferir(c, r, dest / "geo5", pasta_exe, log)
    figs = {f: getattr(croquis, f)(c, r, dest / f"{f}.png") for f in ("secao", "empuxos", "esforcos")}
    doc = memoria.montar(c, r, figs, geo)
    arq = documento.para_html(doc, dest / "memoria.html")
    documento.para_docx(doc, dest / "memoria.docx", log=log)
    tex = documento.para_latex(doc, dest, "memoria")
    documento.para_pdf(Path(tex), arq, log=log)
    (dest / "resultado.json").write_text(json.dumps({"manual": r, "geo5": geo}, ensure_ascii=False, indent=1, default=str),
                                         encoding="utf-8")
    log(f"Memória: {arq}")
    return {"pasta": dest, "html": arq, "calculo": r, "geo5": geo}
