"""Servidor local da interface (http://127.0.0.1:porta). Só atende o próprio computador."""
from __future__ import annotations

import json
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import calculo, caso, fluxo, geometria

INTERFACE = fluxo.RAIZ / "interface"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".pdf": "application/pdf", ".png": "image/png",
         ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
ESTADO = {"rodando": False, "log": [], "pasta": None, "erro": None}
PASTA_EXE = None
PROGRAMA = "geo5"


def _rodar(entrada, no_programa, conexao=None):
    """no_programa: calcula também no GEO5 ou no PLAXIS, conforme o programa aberto."""
    try:
        log = lambda s: ESTADO["log"].append(str(s))       # noqa: E731
        if PROGRAMA == "plaxis":
            from .plaxis import fluxo as FP
            r = FP.executar(entrada, no_programa, conexao, log)
        else:
            r = fluxo.executar(entrada, no_programa, PASTA_EXE, log)
        ESTADO["pasta"] = r["pasta"].name
    except Exception as e:  # noqa: BLE001
        ESTADO["erro"] = str(e)
    finally:
        ESTADO["rodando"] = False


def _abrir_plaxis(cx):
    """Abre o PLAXIS com o servidor de scripts, fora da árvore deste processo: ele continua aberto se este programa fechar."""
    from .plaxis.api import ler_senha
    from .plaxis.entrada import CONEXAO
    exe = cx.get("exe") or CONEXAO["exe"]
    if not Path(exe).is_file():
        raise ValueError(f"Executável do PLAXIS não encontrado: {exe}")
    cmd = [exe, f"--AppServerPort={int(cx.get('porta') or CONEXAO['porta'])}", f"--AppServerPassword={ler_senha(cx.get('senha'))}"]
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(cmd, creationflags=base | subprocess.CREATE_BREAKAWAY_FROM_JOB, close_fds=True)
    except OSError:
        subprocess.Popen(cmd, creationflags=base, close_fds=True)


def _otimizador(caminho, d=None):
    """Módulo opcional: sem o arquivo otimizador.py, a tela só não mostra a aba dele."""
    try:
        from . import otimizador
    except ImportError:
        raise ValueError("O otimizador não está instalado") from None
    return otimizador.api(caminho, d)


def _vista(d):
    d, faltam = geometria.provisorio(d)
    if PROGRAMA == "plaxis":
        from .plaxis import entrada as EP
        nums = {k for k, *_ in EP.CAMPOS}
        c = caso.normalizar({**d, "empuxo": "ativo", "frente": "nenhuma", "subpressao": "nao"})
        c["D"] = min(float(d.get("D") or 0), c["H"])
        c["zwf"] = float(d["zwf"]) if d.get("zwf") not in (None, "") and c["zw"] is not None else None
        faltam = [k for k in faltam if k in nums]
    else:
        c = caso.normalizar(d)
    return {**geometria.vista3d(c), "esquema": geometria.esquema(c), "faltam": faltam}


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
        if u == "/api/campos" and PROGRAMA == "plaxis":
            from .plaxis import entrada as EP
            return self._json({"programa": PROGRAMA, "campos": EP.CAMPOS, "camada": EP.CAMADA, "opcoes": EP.OPCOES, "quando": EP.QUANDO,
                               "quadro_terreno": EP.G_TER, "conexao": EP.CONEXAO,
                               "exemplo": caso.ler(fluxo.RAIZ / "exemplos/exemplo_plaxis.json")})
        if u == "/api/campos":
            return self._json({"campos": caso.CAMPOS, "camada": caso.CAMADA, "opcoes": caso.OPCOES, "quando": caso.QUANDO,
                               "exemplo": caso.ler(fluxo.RAIZ / "exemplos/exemplo_generico.json")})
        if u.startswith("/api/otimizador/") and PROGRAMA == "geo5":
            try:
                return self._json(_otimizador(u.rsplit("/", 1)[1]))
            except ValueError as e:
                return self._json({"erro": str(e)}, 404)
        if u == "/slide_global.js" and PROGRAMA == "geo5":
            import slide_global
            return self._envia(slide_global.tela(), TIPOS[".js"])
        if u == "/api/estado":
            return self._json(ESTADO)
        if u.startswith("/resultados/"):
            return self._arquivo(fluxo.RESULTADOS, u[len("/resultados/"):])
        return self._arquivo(INTERFACE, ("plaxis.html" if PROGRAMA == "plaxis" else "index.html") if u == "/" else u.lstrip("/"))

    def do_POST(self):  # noqa: N802
        # só a própria página pode mandar calcular
        if self.headers.get("Origin") not in (None, f"http://{self.headers.get('Host')}"):
            return self._json({"erro": "origem não permitida"}, 403)
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            if self.path == "/api/vista":
                return self._json(_vista(d))
            if PROGRAMA == "plaxis" and self.path == "/api/calcular":
                from .plaxis.fluxo import conferir
                return self._json(conferir(d))
            if PROGRAMA == "plaxis" and self.path == "/api/abrir_plaxis":
                _abrir_plaxis(d)
                return self._json({"ok": True})
            if self.path.startswith("/api/otimizador/") and PROGRAMA == "geo5":
                return self._json(_otimizador(self.path.rsplit("/", 1)[1], d))
            if self.path == "/api/slide_global" and PROGRAMA == "geo5":
                import slide_global
                from . import para_slide
                return self._json(slide_global.atender(d, para_slide, fluxo.RESULTADOS))
            if self.path == "/api/calcular":
                return self._json(calculo.calcular(caso.normalizar(d)))
            if self.path == "/api/memoria":
                if ESTADO["rodando"]:
                    return self._json({"erro": "Já há um cálculo em andamento"}, 409)
                if PROGRAMA == "plaxis":
                    from .plaxis import entrada as EP
                    EP.normalizar(d["entrada"])
                else:
                    caso.normalizar(d["entrada"])
                ESTADO.update(rodando=True, log=[], pasta=None, erro=None)
                threading.Thread(target=_rodar, args=(d["entrada"], bool(d["programa"]), d.get("conexao")), daemon=True).start()
                return self._json({"ok": True})
        except (ValueError, KeyError, RuntimeError) as e:
            return self._json({"erro": str(e)}, 400)
        return self._json({"erro": "não encontrado"}, 404)


def servir(porta, abrir=True, pasta_exe=None, programa="geo5"):
    global PASTA_EXE, PROGRAMA
    PASTA_EXE, PROGRAMA = pasta_exe, programa
    srv = ThreadingHTTPServer(("127.0.0.1", porta), Tratador)
    url = f"http://127.0.0.1:{porta}/"
    print(f"Muro de blocos: {url} (feche esta janela para encerrar)")
    if abrir:
        webbrowser.open(url)
    srv.serve_forever()
