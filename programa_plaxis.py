"""Muro de blocos no PLAXIS 2D: modelo, cálculo, verificações e memória.

    python programa_plaxis.py                          interface no navegador
    python programa_plaxis.py --entrada x.json         calcula no PLAXIS aberto e grava a memória
    python programa_plaxis.py --entrada x.json --so-modelo   só confere a entrada e grava a memória do modelo
A senha do servidor de scripts vem da variável PLAXIS_PASSWORD ou de windows/senha_plaxis.txt.
"""
import argparse
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada")
    ap.add_argument("--so-modelo", action="store_true")
    ap.add_argument("--porta", type=int, default=8795)
    ap.add_argument("--porta-plaxis", type=int)
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    if a.entrada:
        from muro import caso
        from muro.plaxis import fluxo
        r = fluxo.executar(caso.ler(a.entrada), not a.so_modelo, {"porta": a.porta_plaxis})
        for x in r["resultados"]:
            for q in x["ver"]["quadro"]:
                print(f"{x['modelo']} {'ok ' if q['ok'] else 'NÃO'} {q['nome']}: {q['valor']:.3f} (limite {q['limite']}, {q['fase']})")
            for s in x["ver"]["avisos"]:
                print("aviso:", s)
        return 0 if r["ok"] or a.so_modelo else 2
    from muro.servidor import servir
    servir(a.porta, not a.sem_navegador, programa="plaxis")


if __name__ == "__main__":
    sys.exit(main())
