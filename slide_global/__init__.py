"""Botão "Verificar estabilidade global": monta o modelo do Slide 6.0 com os dados do projeto e o abre pronto para calcular.

Pasta independente do app. Para levar a outro app, veja LEIA.md.
"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

from . import abrir as _abrir, modelo, opcoes, previa
from .arquivo import ErroSlide

__all__ = ["ErroSlide", "atender", "gerar", "tela"]


def tela():
    """O JavaScript da janela, para o servidor do app entregar em /slide_global.js."""
    return (Path(__file__).resolve().parent / "tela.js").read_bytes()


def gerar(app, caso, op, respostas, pasta):
    """Grava o modelo em uma pasta nova dentro de `pasta`. Devolve (caminho do .slim, modelo montado)."""
    m = modelo.montar(app.dados(caso, op, respostas), op)
    nome = re.sub(r"[^\w\-]+", "_", m["nome"]).strip("_")[:50] or "muro"
    base, k = Path(pasta) / f"{time.strftime('%Y%m%d_%H%M%S')}_slide_{nome}", 1
    dest = base
    while dest.exists():
        k += 1
        dest = base.with_name(f"{base.name}_{k}")
    dest.mkdir(parents=True)
    slim = dest / "estabilidade_global.slim"
    modelo.gravar(m, slim)
    (dest / "previa.png").write_bytes(previa.png(m))
    (dest / "caso.json").write_text(json.dumps({**caso, "slide": op, "slide_respostas": respostas}, ensure_ascii=False, indent=1), encoding="utf-8")
    return slim, m


def atender(corpo, app, pasta):
    """Pedido da tela. corpo: {caso, opcoes, respostas, acao: "preparar" | "gerar" | "abrir"}. app: o adaptador (LEIA.md)."""
    caso, acao = corpo["caso"], corpo.get("acao") or "preparar"
    extras = app.campos(caso)
    resp = {k: v for k, v in (corpo.get("respostas") or {}).items() if v not in (None, "")}
    if acao == "preparar":
        padrao = opcoes.normalizar({}, extras)
        return {"campos": [*extras, *opcoes.CAMPOS], "opcoes": {**padrao, **{k: v for k, v in (corpo.get("opcoes") or {}).items() if k in padrao}},
                "pendencias": app.pendencias(caso, resp)}
    op = opcoes.normalizar(corpo.get("opcoes"), extras)
    falta = app.pendencias(caso, resp)
    if falta:
        return {"pendencias": falta}
    slim, m = gerar(app, caso, op, resp, pasta)
    out = {"arquivo": str(slim), "avisos": m["avisos"], "previa": "data:image/png;base64," + base64.b64encode((slim.parent / "previa.png").read_bytes()).decode(),
           "FS_manual": (m["circulo"] or {}).get("FS"), "circular": op["superficie"] == "circular", "aberto": False}
    if acao == "abrir":
        try:
            _abrir.abrir(op["exe"], slim)
            out["aberto"] = True
        except ErroSlide as e:
            out["erro_abrir"] = str(e)
    return out
