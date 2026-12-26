"""Abre o modelo no Slide.exe escolhido, sem calcular nem mexer na janela."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .arquivo import ErroSlide

INSTALACOES = [Path("C:/Program Files (x86)/Rocscience/Slide 6.0"), Path("C:/Program Files/Rocscience/Slide 6.0")]


def ambiente():
    """A cópia do Slide na área de trabalho não tem todas as DLLs (htmlayout.dll). A pasta da instalação entra no PATH só deste
    processo; nada é copiado."""
    env = dict(os.environ)
    env["PATH"] = ";".join([env.get("PATH", ""), *(str(d) for d in INSTALACOES if d.exists())])
    return env


def abrir(exe, slim):
    exe = Path(exe)
    if exe.name.lower() != "slide.exe" or not exe.is_file():
        raise ErroSlide(f"não achei o Slide em {exe}. Corrija o caminho no campo Slide.exe; o modelo já está gravado em {slim}")
    try:
        subprocess.Popen([str(exe), str(slim)], cwd=str(Path(slim).parent), env=ambiente())
    except OSError as e:
        raise ErroSlide(f"o Windows não abriu o Slide ({e}). O modelo está gravado em {slim}") from None
