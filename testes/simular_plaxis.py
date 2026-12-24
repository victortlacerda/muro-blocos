"""Fluxo inteiro com o PLAXIS falso, para ver a memória e as figuras: python testes/simular_plaxis.py [pasta de saída]
As tensões são as do cálculo analítico. Os números não são do PLAXIS."""
import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R / "testes/fakes"), str(R / "testes")]
import test_plaxis as TP  # noqa: E402
from plxscripting import easy  # noqa: E402
from muro.plaxis import entrada as E, fluxo as F, trava as Tr  # noqa: E402

if __name__ == "__main__":
    F.RESULTADOS = Path(sys.argv[1]) if len(sys.argv) > 1 else F.RESULTADOS / "simulado"
    Tr.ARQ = F.RESULTADOS / "simulado.lock"
    Tr.ARQ.parent.mkdir(parents=True, exist_ok=True)
    d = {**json.loads((R / "exemplos/exemplo_plaxis.json").read_text("utf-8")), "nome": "Simulado, sem PLAXIS", "D": 0,
         "zw": 1.4, "zwf": 2.4, "modelo_solo": "MC e HS"}
    easy.CAMPO = TP.campo_analitico(E.normalizar(d))
    r = F.executar(d, True, {"senha": "x", "python": "-"})
    print(r["pasta"])
