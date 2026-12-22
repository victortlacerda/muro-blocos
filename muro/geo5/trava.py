"""Trava do GEO5: outros apps de muro usam as mesmas janelas e a mesma área de transferência. A criação do arquivo é
exclusiva, e cada programa só apaga a sua trava."""
import contextlib
import os
import time
from pathlib import Path

ARQ = Path.home() / "geo5_testes" / "GEO5_EM_USO.lock"


@contextlib.contextmanager
def trava(espera=1800, log=print):
    ARQ.parent.mkdir(exist_ok=True)
    t0, avisou = time.time(), False
    while True:
        try:
            fd = os.open(ARQ, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.time() - t0 > espera:
                raise RuntimeError(f"O GEO5 está em uso por outro programa (arquivo {ARQ}).") from None
            if not avisou:
                log("GEO5 em uso por outro app: esperando a vez...")
                avisou = True
            time.sleep(3)
    try:
        os.write(fd, f"muro-blocos {time.strftime('%Y-%m-%d %H:%M:%S')} pid {os.getpid()}".encode())
        os.close(fd)
        yield
    finally:
        ARQ.unlink(missing_ok=True)
