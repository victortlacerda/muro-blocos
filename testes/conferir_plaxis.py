"""Bateria no PLAXIS real: python testes/conferir_plaxis.py [casos ou arquivos .json]. Espera o PLAXIS ficar livre (nenhum aberto e nenhuma trava),
abre um próprio, calcula os casos e fecha só o que abriu. Para no primeiro caso que falhar."""
import contextlib
import json
import secrets
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
from muro.plaxis import entrada as E, fluxo as F, trava as T  # noqa: E402

BASE = json.loads((R / "exemplos/exemplo_plaxis.json").read_text("utf-8"))
CASOS = {
    "simples": {},
    "sem_solo_na_frente_hs": dict(D=0, modelo_solo="HS"),
    "sobe": dict(terreno_tipo="sobe", ter_d=2, ter_s=2.5, bt=1.8),
    "dois_dente_agua": dict(forma="dois_dente", t2=.39, n2=4, x1=.7, x2=.3, x3=.3, zw=1.4, zwf=2.0, bt=1.8),
    "degrau": dict(terreno_tipo="parede", ter_x1=2.5, ter_z1=1),
}


def aberto():
    s = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Plaxis2DXInput.exe", "/NH"], capture_output=True, text=True, errors="replace").stdout
    return "Plaxis2DXInput" in s


def porta_livre(p=10000):
    """Primeira porta em que ninguém escuta: a 10000 pode ser de outro PLAXIS (o 3D, por exemplo)."""
    for q in range(p, p + 50):
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(("127.0.0.1", q)):
                return q
    raise SystemExit("Nenhuma porta livre para o PLAXIS")


@contextlib.contextmanager
def vez(horas=10, folga=10):
    """Só entra com o PLAXIS fechado há `folga` minutos seguidos: outro app pode estar entre duas rodadas."""
    t0 = livre = time.time()
    while time.time() - t0 < horas * 3600:
        if aberto() or T.ARQ.exists():
            livre = time.time()
        elif time.time() - livre >= folga * 60:
            with T.trava(horas * 3600):
                if not aberto():
                    yield
                    return
        time.sleep(20)
    raise SystemExit("O PLAXIS não ficou livre")


def main(nomes):
    with vez(folga=0 if "--ja" in sys.argv else 10):
        print("PLAXIS livre", time.strftime("%H:%M:%S"), flush=True)
        F_trava, senha, porta = T.trava, secrets.token_hex(8), porta_livre()
        T.trava = lambda *a, **k: contextlib.nullcontext()           # a vez já é desta bateria
        p = subprocess.Popen([E.CONEXAO["exe"], f"--AppServerPort={porta}", f"--AppServerPassword={senha}"])
        try:
            time.sleep(60)
            for n in nomes:
                try:
                    d = json.loads(Path(n).read_text("utf-8")) if n.endswith(".json") else {**BASE, "nome": f"teste {n}", **CASOS[n]}
                    r = F.executar(d, True, {"senha": senha, "porta": porta}, lambda s: print("  ", s, flush=True))
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
                    break
                print("==", n, r["pasta"], flush=True)
                for x in r["resultados"]:
                    for q in x["ver"]["quadro"]:
                        print(f"   {x['modelo']} {'ok ' if q['ok'] else 'NÃO'} {q['nome']}: {q['valor']:.3f} ({q['fase']})")
                    print("   resíduo %:", [round(100 * f["residuo_rel"], 1) for f in x["ver"]["fases"]], "avisos:", x["ver"]["avisos"], "faltou:", x["res"]["faltou"],
                          "prints:", len(x["res"]["prints"]), "curva:", len((x["res"]["curva_msf"] or {"msf": []})["msf"]), flush=True)
        finally:
            T.trava = F_trava
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)


if __name__ == "__main__":
    main([a for a in sys.argv[1:] if a != "--ja"] or list(CASOS))
