"""Servidor local da interface (http://127.0.0.1:porta). Só atende o próprio computador."""
from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from . import calculo, caso, fluxo, geometria

INTERFACE = fluxo.RAIZ / "interface"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".pdf": "application/pdf", ".png": "image/png",
         ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
ESTADO = {"rodando": False, "log": [], "pasta": None, "erro": None}
PASTA_EXE = None


def _rodar(entrada, geo5):
    try:
        r = fluxo.executar(entrada, geo5, PASTA_EXE, log=lambda s: ESTADO["log"].append(str(s)))
        ESTADO["pasta"] = r["pasta"].name
    except Exception as e:  # noqa: BLE001
        ESTADO["erro"] = str(e)
    finally:
        ESTADO["rodando"] = False


class Tratador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _envia(self, corpo, tipo, cod=200):
        self.send_response(cod)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, obj, cod=200):
        self._envia(json.dumps(obj, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8", cod)

    def _arquivo(self, base, nome):
        p = (base / nome).resolve()
        if not p.is_relative_to(base.resolve()) or not p.is_file() or p.suffix not in TIPOS:
            return self._json({"erro": "não encontrado"}, 404)
        self._envia(p.read_bytes(), TIPOS[p.suffix])

    def do_GET(self):  # noqa: N802
        u = unquote(urlparse(self.path).path)
        if u == "/api/campos":
            return self._json({"campos": caso.CAMPOS, "camada": caso.CAMADA, "opcoes": caso.OPCOES, "quando": caso.QUANDO,
                               "exemplo": caso.ler(fluxo.RAIZ / "exemplos/exemplo_generico.json")})
        if u == "/api/estado":
            return self._json(ESTADO)
        if u.startswith("/resultados/"):
            return self._arquivo(fluxo.RESULTADOS, u[len("/resultados/"):])
        return self._arquivo(INTERFACE, "index.html" if u == "/" else u.lstrip("/"))

    def do_POST(self):  # noqa: N802
        # só a própria página pode mandar calcular
        if self.headers.get("Origin") not in (None, f"http://{self.headers.get('Host')}"):
            return self._json({"erro": "origem não permitida"}, 403)
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            if self.path == "/api/vista":
                d, faltam = geometria.provisorio(d)
                c = caso.normalizar(d)
                return self._json({**geometria.vista3d(c), "esquema": geometria.esquema(c), "faltam": faltam})
            if self.path == "/api/calcular":
                return self._json(calculo.calcular(caso.normalizar(d)))
            if self.path == "/api/memoria":
                if ESTADO["rodando"]:
                    return self._json({"erro": "Já há um cálculo em andamento"}, 409)
                caso.normalizar(d["entrada"])
                ESTADO.update(rodando=True, log=[], pasta=None, erro=None)
                threading.Thread(target=_rodar, args=(d["entrada"], bool(d["geo5"])), daemon=True).start()
                return self._json({"ok": True})
        except (ValueError, KeyError) as e:
            return self._json({"erro": str(e)}, 400)
        return self._json({"erro": "não encontrado"}, 404)


def servir(porta, abrir=True, pasta_exe=None):
    global PASTA_EXE
    PASTA_EXE = pasta_exe
    srv = ThreadingHTTPServer(("127.0.0.1", porta), Tratador)
    url = f"http://127.0.0.1:{porta}/"
    print(f"Muro de blocos: {url} (feche esta janela para encerrar)")
    if abrir:
        webbrowser.open(url)
    srv.serve_forever()
