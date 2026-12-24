"""Roda todos os testes em paralelo, um processo para cada: python testes/rodar.py [quantos ao mesmo tempo]"""
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def nomes(s):
    for t in s:
        if isinstance(t, unittest.TestSuite):
            yield from nomes(t)
        else:
            yield t.id()


def um(nome):
    r = subprocess.run([sys.executable, "-m", "unittest", nome], cwd=AQUI, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return nome, r.returncode, r.stderr


if __name__ == "__main__":
    lista = list(nomes(unittest.defaultTestLoader.discover(str(AQUI), "test_*.py")))
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as ex:
        res = list(ex.map(um, lista))
    ruins = [r for r in res if r[1]]
    for n, _, e in ruins:
        print("FALHOU", n, e[-3000:], sep="\n")
    print(f"{len(res) - len(ruins)} de {len(res)} testes passaram")
    sys.exit(bool(ruins))
