"""Trava do GEO5: outros apps de muro usam as mesmas janelas e a mesma área de transferência. A criação do arquivo é
exclusiva, e cada programa só apaga a sua trava."""
import contextlib
import os
import time
from pathlib import Path

ARQ = Path.home() / "geo5_testes" / "GEO5_EM_USO.lock"


DESCANSO = 75       # segundos entre duas rodadas deste programa, para os outros apps terem a vez
_soltou = 0.0
ESPERA = 3600        # quanto esperar pela vez (s)


@contextlib.contextmanager
def trava(espera=None, log=print):
    global _soltou
    ARQ.parent.mkdir(exist_ok=True)
    time.sleep(max(_soltou + DESCANSO - time.time(), 0) if _soltou else 0)
    t0, avisou = time.time(), False
    while True:
        try:
            fd = os.open(ARQ, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.time() - t0 > (espera or ESPERA):
                raise RuntimeError(f"O GEO5 está em uso por outro programa (arquivo {ARQ}).") from None
            if not avisou:
                log("GEO5 em uso por outro app: esperando a vez...")
                avisou = True
            time.sleep(1)
    try:
        os.write(fd, f"muro-blocos {time.strftime('%Y-%m-%d %H:%M:%S')} pid {os.getpid()}".encode())
        os.close(fd)
        yield
    finally:
        ARQ.unlink(missing_ok=True)
        _soltou = time.time()
