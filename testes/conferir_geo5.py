"""Roda vários muros no GEO5 e mostra a comparação com o cálculo manual. Uso: python testes/conferir_geo5.py [nomes]"""
import json, sys, traceback
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
from muro import calculo as K, caso as C
from muro.geo5 import masonry as M, trava

trava.ESPERA = 6 * 3600     # a bateria pode esperar bastante pela vez

CASOS = {
    "degrau_dente_berma": dict(forma="dois_dente", t2=.43, n2=4, x1=.7, x2=.3, x3=.3, h=.2, n_fiadas=11, bt=1.8, terreno_tipo="berma",
                               ter_x1=.5, ter_x2=1.0, ter_x3=.8, ter_x4=1.0, ter_z1=.5, ter_z2=.4),
    "sobe": dict(terreno_tipo="sobe", ter_d=2, ter_s=2),
    "sobe_desce": dict(terreno_tipo="sobe_desce", ter_x1=.5, ter_x2=1.5, ter_x3=.8, ter_x4=1.5, ter_z1=.7, ter_z2=.5),
    "desce": dict(terreno_tipo="desce", ter_d=1.5, ter_s=2),
    "sobe_parede": dict(terreno_tipo="sobe_parede", ter_x1=.5, ter_x2=1, ter_x3=1, ter_z1=.5, ter_z2=1),
    "pontos": dict(terreno_tipo="pontos", ter_h=.2, terreno_pts="1 -0,2; 3 0,6; 6 0,6", t=.24, c_v=.04),
    "agua_frente": dict(zw=1.2, subpressao="sim", frente="repouso", D=.8, forma="dente", x1=.7, x2=.3, x3=.4, bt=1.8),
    "repouso": dict(empuxo="repouso", frente="passivo", D=.6, a=5, bt=2.0),
}

if __name__ == "__main__":
    for nome in sys.argv[1:] or CASOS:
        try:
            c = C.normalizar({**C.ler(R / "testes/caso_base.json"), "nome": nome, **CASOS[nome]})
            r = K.calcular(c)
            g = M.conferir(c, r, R / "testes_geo5" / "conferir" / nome, log=lambda *a: print("  ", *a, flush=True) if "não" in str(a) else None)
            (R / "testes_geo5" / "conferir" / nome / "comparacao.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
            print("==", nome)
            for l in g["linhas"]:
                print("  %-44s %10s %10s %8s" % tuple(l))
        except Exception:
            print("==", nome, "FALHOU"); traceback.print_exc(file=sys.stdout, limit=-3)
        sys.stdout.flush()
