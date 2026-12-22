"""Muro de blocos: cálculo manual, conferência no GEO5 2024 Masonry Wall e memória.

    python programa_geo5.py                          interface no navegador
    python programa_geo5.py --entrada x.json         calcula, confere no GEO5 e grava a memória
    python programa_geo5.py --entrada x.json --so-calculo   sem abrir o GEO5
"""
import argparse
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada")
    ap.add_argument("--so-calculo", action="store_true")
    ap.add_argument("--porta", type=int, default=8794)
    ap.add_argument("--geo5", help="pasta do GEO5 2024")
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    if a.entrada:
        from muro import caso, fluxo
        r = fluxo.executar(caso.ler(a.entrada), not a.so_calculo, a.geo5)
        for q in r["calculo"]["quadro"]:
            print(("ok      " if q["ok"] else "NÃO     ") + f"{q['nome']}: {q['valor']:.3f} (limite {q['limite']:g})")
        return 0 if r["calculo"]["ok"] else 2
    from muro.servidor import servir
    servir(a.porta, not a.sem_navegador, a.geo5)


if __name__ == "__main__":
    sys.exit(main())
