"""Vez no PLAXIS: outros apps usam o mesmo servidor de scripts, e duas conexões ao mesmo tempo derrubam uma à outra. A criação
do arquivo é exclusiva, e cada programa só apaga a sua trava."""
import contextlib
import os
import time
from pathlib import Path

ARQ = Path.home() / "plaxis_testes" / "PLAXIS_EM_USO.lock"


@contextlib.contextmanager
def trava(espera, log=print):
    """Espera a vez por até `espera` segundos."""
    ARQ.parent.mkdir(exist_ok=True)
    t0, avisou = time.time(), False
    while True:
        try:
            fd = os.open(ARQ, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.time() - t0 > espera:
                quem = ARQ.read_text(encoding="utf-8", errors="replace").strip() if ARQ.exists() else ""
                raise RuntimeError(f"O PLAXIS está em uso por outro app ({quem}). Se nenhum estiver calculando, apague {ARQ}.") from None
            if not avisou:
                log("PLAXIS em uso por outro app: esperando a vez...")
                avisou = True
            time.sleep(1)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"muro-blocos {time.strftime('%Y-%m-%d %H:%M:%S')} pid {os.getpid()}")
        yield
    finally:
        ARQ.unlink(missing_ok=True)
