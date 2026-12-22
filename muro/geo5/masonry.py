"""GEO5 Masonry Wall: leva o caso, calcula, lê o relatório e compara com o cálculo manual.

1. Sheeting Check: File > Import > GEO5 XML (perfil_xml.py) e Edit > Copy data;
2. Masonry Wall: Edit > Paste data into new project (solos, perfil, sobrecarga e configuração Brasil);
3. na tela: Types of blocks, Geometry, Material, Foundation, Terrain, Water, FF resistance, Stage settings;
4. Bearing cap. (R informada) e Dimensioning (armadura da junta 1);
5. File > Print document em texto. O programa confere que o relatório tem a geometria e os solos do caso."""
from __future__ import annotations

import re
import time
from pathlib import Path

from .. import calculo as K, terreno as T
from . import driver as G
from .foto import foto as tirar_foto
from .perfil_xml import gerar_xml
from .trava import trava

INPUT = {"Types of blocks": 3, "Geometry": 4, "Material": 5, "Foundation": 9, "Terrain": 10, "Water": 11, "FF resistance": 13,
         "Stage settings": 17}      # posição no menu Input
ANALYSIS = {"Verification": 1, "Bearing cap.": 2, "Dimensioning": 3}
FORMA = {"dente": 0, "simples": 1, "dois_dente": 2, "dois": 3}      # ordem das figuras do quadro Geometry
CATALOGO = [(0.14, 0.20), (0.19, 0.20), (0.29, 0.20)]               # blocos de um projeto novo


def _pos(c):
    r = c.rectangle()
    return r.top, r.left


class Tela:
    def __init__(self, g):
        self.g = g

    def quadro(self, nome):
        menu, k = ("%i", INPUT[nome]) if nome in INPUT else ("%a", ANALYSIS[nome])
        for _ in range(3):
            self.g._restaurar()
            if self.g._menu([menu], self.g._popup_aberto):
                self.g.main.type_keys("{DOWN}" * k + "{ENTER}", set_foreground=True)
                t0 = time.time()
                while time.time() - t0 < 12:
                    time.sleep(0.4)
                    for c in self._tudo():
                        if c.class_name().lower().startswith("tsubform") and c.is_visible() and c.window_text().strip() == nome:
                            time.sleep(0.4)
                            self.sub = c
                            return
            self.g.log(f"  (o quadro {nome} não abriu; tentando de novo)")
        raise G.ErroGeo5(f"O quadro {nome} do Masonry Wall não abriu")

    def _tudo(self):
        from pywinauto.controls.hwndwrapper import InvalidWindowHandle
        try:
            return self.g.main.descendants()
        except InvalidWindowHandle:
            return []

    def ctrl(self, classe, onde=None):
        from pywinauto.controls.hwndwrapper import InvalidWindowHandle
        for k in range(20):                 # um controle que fecha durante a leitura faz o pywinauto falhar
            try:
                return sorted([c for c in (onde or self.sub).descendants() if c.class_name() == classe and c.is_visible()], key=_pos)
            except InvalidWindowHandle:
                time.sleep(0.3)
        raise G.ErroGeo5("A tela do Masonry Wall não parou de mudar")

    def esperar(self, classe, n, t=15):
        """Controles de uma classe, quando já houver pelo menos n na tela."""
        t0 = time.time()
        while len(cs := self.ctrl(classe)) < n:
            if time.time() - t0 > t:
                raise G.ErroGeo5(f"O quadro não mostrou os campos esperados ({classe}: {len(cs)} de {n})")
            time.sleep(0.3)
        return cs

    def campos(self, onde=None):
        return [c for c in self.ctrl("TEnvTextInputControl", onde) if c.is_enabled()]

    def figura(self, k):
        bs = [b for b in self.ctrl("TEnvButton") if not b.window_text().strip()]
        y = min(b.rectangle().top for b in bs)
        sorted([b for b in bs if b.rectangle().top - y < 8], key=lambda b: b.rectangle().left)[k].click()
        time.sleep(1)

    def lista(self, dd, k):
        """k: posição na lista; None: o último item."""
        dd.set_focus()
        time.sleep(0.2)
        dd.type_keys("{END}" if k is None else "{HOME}" + "{DOWN}" * k, set_foreground=False)
        time.sleep(0.8)
        self.erro()

    def digitar(self, campo, v, casas=2):
        """Digita e lê de volta. Tecla perdida deixa o campo vazio ou com outro valor: digita de novo."""
        txt = f"{v:.{casas}f}".replace(".", ",") if casas else f"{v:g}"
        x = None
        for k in range(4):
            campo.click()
            time.sleep(0.15)
            campo.type_keys("{HOME}+{END}{DEL}^a{BACKSPACE}" + txt + "{TAB}", set_foreground=True)
            time.sleep(0.4)
            try:
                self.erro()
            except G.ErroGeo5:
                if k == 3:
                    raise
                time.sleep(0.5)
                continue
            x = campo.parent().window_text().strip()
            try:
                if abs(float(x.replace(".", "").replace(",", ".")) - round(v, casas)) < 0.6 * 10 ** -casas:
                    return
            except ValueError:
                pass
        raise G.ErroGeo5(f"O GEO5 ficou com {x!r} num campo em que o programa digitou {txt}")

    def erro(self):
        m = self.g._visivel("TMsgBox")
        if m is not None:
            txt = " ".join(c.window_text() for c in m.descendants() if c.window_text()).strip()
            self.g._responder(m, ("OK",))
            raise G.ErroGeo5(f"O GEO5 recusou um valor: {txt[:300]}")

    def dialogo(self, t=10):
        t0 = time.time()
        while time.time() - t0 < t:
            for w in self.g.janelas():
                if w.is_visible() and w.handle != self.g.main.handle and w.class_name() not in ("TApplication", "#32768", "SysShadow"):
                    time.sleep(0.3)
                    return w
            time.sleep(0.3)
        raise G.ErroGeo5("O diálogo do Masonry Wall não abriu")

    def botao(self, onde, *nomes):
        t0 = time.time()
        while time.time() - t0 < 12:            # a tela pode demorar a mostrar os botões
            for n in nomes:
                for b in self.ctrl("TEnvButton", onde):
                    if b.window_text().replace("&", "").strip() == n:
                        b.click()
                        time.sleep(0.8)
                        self.erro()
                        return
            time.sleep(0.4)
        raise G.ErroGeo5(f"Não achei o botão {nomes[0]}: {[b.window_text() for b in self.ctrl('TEnvButton', onde)]}")


def blocos(t, c):
    """Posição, na lista de tipos, dos blocos de largura t e (com duas larguras) do que completa t2."""
    tipos, novos = list(CATALOGO), []
    larg = [c["t"]] + ([round(c["t2"] - c["t"], 3)] if c["n2"] else [])
    for b in larg:
        if not any(abs(b - x) < 1e-6 and abs(c["h_bloco"] - h) < 1e-6 for x, h in tipos):
            tipos.append((b, c["h_bloco"]))
            novos.append(b)
    if novos:
        t.quadro("Types of blocks")
        t.botao(t.sub, "Add")
        for b in novos:
            d = t.dialogo()
            nome, lb, lh = t.campos(d)[:3]
            nome.click()
            nome.type_keys("^a{BACKSPACE}" + f"{b * 1000:.0f}" + "{SPACE}x{SPACE}" + f"{c['h_bloco'] * 1000:.0f}" + "{TAB}", set_foreground=True)
            t.digitar(lb, b)
            t.digitar(lh, c["h_bloco"])
            t.botao(d, "Add")
        for w in t.g.janelas():
            if w.is_visible() and w.handle != t.g.main.handle and w.class_name() not in ("TApplication", "#32768", "SysShadow"):
                t.botao(w, "Cancel", "Close")
    return [next(i for i, (x, h) in enumerate(tipos) if abs(b - x) < 1e-6 and abs(c["h_bloco"] - h) < 1e-6) for b in larg]


def geometria(t, c, tipos):
    t.quadro("Geometry")
    t.figura(FORMA[c["forma"]])
    cs = t.campos()
    cols = sorted({x.rectangle().left for x in cs})
    v = [x for x in cs if x.rectangle().left == cols[0]]
    for campo, k in zip(v, ("bp", "bt", "hs", "h")):
        t.digitar(campo, c[k])
    if c["dente"]:
        for campo, k in zip([x for x in cs if x.rectangle().left == cols[1]], ("x1", "x2", "x3")):
            t.digitar(campo, c[k])
    dd = t.ctrl("TEnvDropDown")
    numero = lambda k: [x for x in t.campos() if abs(x.rectangle().top - dd[k].rectangle().top) < 12        # noqa: E731
                        and 0 < dd[k].rectangle().left - x.rectangle().right < 30][0]
    if c["n2"]:                     # Row 1: fiadas de baixo, com dois blocos lado a lado; Row 2: fiadas de cima
        t.digitar(numero(0), c["n2"], 0)
        t.lista(dd[0], tipos[0])
        t.lista(dd[1], tipos[1])
        t.digitar(numero(2), c["n_fiadas"] - c["n2"], 0)
        t.lista(dd[2], tipos[0])
    else:
        t.digitar(numero(0), c["n_fiadas"], 0)
        t.lista(dd[0], tipos[0])
    fk = t.ctrl("TEnvDropDown")[-1]
    t.lista(fk, None)               # último item: input
    y = fk.rectangle().top
    campos = [x for x in t.campos() if x.rectangle().left > fk.rectangle().right and x.rectangle().top > y - 8]
    t.digitar(campos[0], c["fk"])
    t.digitar(campos[1], c["fvk"])


def material(t, c):
    t.quadro("Material")
    t.digitar(t.campos()[0], c["gamma_muro"])
    fck = c["fck"]
    ecs = min(0.8 + 0.2 * fck / 80, 1.0) * 5600 * fck ** 0.5        # NBR 6118, 8.2.8; não entra na resistência
    for i, nome, vals in ((0, f"C{fck:g}", (fck, 0.3 * fck ** (2 / 3), ecs)), (1, f"CA-{c['fyk'] / 10:g}", (c["fyk"],))):
        t.quadro("Material")
        sorted([b for b in t.ctrl("TEnvButton") if b.window_text().replace("&", "") == "User def."],
               key=lambda b: b.rectangle().left)[i].click()
        d = t.dialogo()
        cs = t.campos(d)
        cs[0].click()
        cs[0].type_keys("^a{BACKSPACE}" + nome.replace(".", ",") + "{TAB}", set_foreground=True)
        for campo, x in zip(cs[1:], vals):
            t.digitar(campo, x)
        t.botao(d, "OK")


def terreno(t, c):
    tipo = c["terreno_tipo"]
    if tipo == T.PLANO and not c["ter_h"]:
        return
    t.quadro("Terrain")
    t.figura(list(T.TIPOS).index(tipo))
    if tipo == T.PONTOS:
        h = c["ter_h"] or 0.0
        t.botao(t.sub, "Add")
        for x, y in T.pontos_texto(c["terreno_pts"]):
            cs = t.campos(t.dialogo())
            t.digitar(cs[0], x)
            t.digitar(cs[1], -(y + h))              # z para baixo, a partir do início do terreno
            t.botao(t.dialogo(), "Add")
        t.botao(t.dialogo(), "Cancel", "Close")
        if h:
            t.digitar(t.campos()[-1], h)
        t.erro()
        return
    cs = t.ctrl("TEnvTextInputControl")
    t.digitar(cs[0], c["ter_h"] or 0.0)
    if tipo in ("inclinado", "sobe", "desce"):
        alvo = dict(zip(("ter_d", "v", "ter_s", "beta"), cs[1:]))
    else:
        esq = min([x.rectangle().left for x in cs[1:]], default=0)
        alvo = {}
        for nome, lado in (("ter_x", True), ("ter_z", False)):
            for i, x in enumerate([x for x in cs[1:] if (x.rectangle().left == esq) == lado], 1):
                alvo[f"{nome}{i}"] = x
    for k in T.TIPOS[tipo][1]:
        t.digitar(alvo[k], c[k])


def preencher(t, c):
    geometria(t, c, blocos(t, c))
    material(t, c)
    t.quadro("Foundation")
    t.lista(t.esperar("TEnvDropDown", 1)[0], 1)           # input parameters of contact base-soil
    t.lista(t.esperar("TEnvDropDown", 2)[1], 0)           # Input angle of friction base-soil
    t.digitar(t.campos()[0], c["psi"])
    t.digitar(t.campos()[1], c["a"])
    terreno(t, c)
    if c["zw"] is not None and c["zw"] < c["H"]:
        t.quadro("Water")
        t.figura(1)
        t.digitar(t.campos()[0], c["zw"])
        if c["subpressao"] == "sim":
            t.lista(t.esperar("TEnvDropDown", 1)[0], 1)   # linear
    if c["frente"] != "nenhuma":
        t.quadro("FF resistance")
        t.figura(1)
        t.lista(t.esperar("TEnvDropDown", 2)[0], {"passivo": 0, "repouso": 1}[c["frente"]])
        solo = c["camadas"].index(K.camada(c, c["H"] - c["D"] / 2))
        t.lista(t.esperar("TEnvDropDown", 2)[1], 1 + solo)        # a lista começa em "(not assigned)"
        t.digitar(t.campos()[0], c["D"])
    if c["empuxo"] == "repouso":
        t.quadro("Stage settings")
        t.lista(t.esperar("TEnvDropDown", 2)[1], 1)


def analises(t, c, foto):
    t.quadro("Verification")
    foto("verificacao")
    t.quadro("Bearing cap.")
    if c["R"]:
        r = [x for x in t.ctrl("TEnvRadioButton") if x.window_text().startswith("Input bearing")][0]
        r.click()
        time.sleep(0.6)
        t.lista(t.esperar("TEnvDropDown", 1)[0], 0)       # rectangle
        t.digitar(t.campos()[0], c["R"])
    foto("base")
    t.quadro("Dimensioning")
    aba = [x for x in t.ctrl("TTabSheet") if x.window_text() == "Dimensioning of joint"][0]
    linhas = t.campos(aba)                          # Front face: ϕ, cobrimento, espaçamento; Back face: os mesmos
    for campo, v in zip(linhas[3:6], (c["phi_v"], c["c_v"] * 1000, c["s_v"] * 1000)):
        t.digitar(campo, v, 1)
    foto("parede")


# ------------------------------------------------------------------ relatório
def _f(x):
    return float(x.strip().replace(",", "."))


def _v(rot, txt, k=0):
    m = re.findall(rot + r"\s*=\s*(-?[\d.,]+)", txt)
    return _f(m[k]) if len(m) > k else None


def ler(txt):
    v, b, d = (txt.find(s) for s in ("\nVerification No.", "\nBearing capacity of foundation soil", "\nDimensioning No."))
    if min(v, b, d) < 0:
        raise G.ErroGeo5("O relatório do Masonry Wall veio incompleto (faltam Verification, Bearing capacity ou Dimensioning)")
    ini, vb, bb, db = txt[:v], txt[v:b], txt[b:d], txt[d:]
    m = re.search(r"Geometry of structure?\s*\n|\nGeometry\s*\n", ini)
    pts = []
    if m:
        for ln in ini[m.end():].split("The origin")[0].splitlines():
            q = ln.split("\t")
            if len(q) >= 3 and q[0].strip().isdigit():
                pts.append((_f(q[1]), _f(q[2])))
    m = re.search(r"Basic soil parameters\s*\n(.*?)\n(?:All soils|Soil parameters)", ini, re.S)
    solos = [ln.split("\t")[1].strip() for ln in m.group(1).splitlines() if ln.split("\t")[0].strip().isdigit()] if m else []
    forcas = []
    for ln in vb.splitlines():
        q = ln.split("\t")
        if len(q) >= 6 and re.fullmatch(r"\s*-?[\d,.]+\s*", q[1]):
            forcas.append([q[0].strip()] + [_f(x) for x in q[1:5]])
    sf = [_f(x) for x in re.findall(r"Safety factor = ([\d.,]+)", vb)]
    r = re.search(r"\n1\t(-?[\d.,]+)\t(-?[\d.,]+)\t(-?[\d.,]+)\t(-?[\d.,]+)\t(-?[\d.,]+)", bb)
    par = lambda a, e: [_f(x) for x in m.groups()] if (m := re.search(     # noqa: E731
        a + r"\s*=\s*([\d.,]+) \S+\s*[<>]\s*(-?[\d.,]+) \S+\s*=\s*" + e, db)) else [None, None]
    return {"pontos": pts, "solos": solos, "forcas": forcas, "Mres": _v("Mres", vb), "Movr": _v("Movr", vb), "Hres": _v("Hres", vb),
            "Hact": _v("Hact", vb), "FS_o": sf[0] if sf else None, "FS_s": sf[1] if len(sf) > 1 else None,
            "N": _f(r.group(2)) if r else None, "e_rel": _f(r.group(4)) if r else None, "sigma": _f(r.group(5)) if r else None,
            "FS_b": _v("Safety factor", bb), "NRd": par("NRd", "NEd"), "MRd": par("MRd", "MEd"), "VRd": par("VRd", "VEd")}


def _contorno(c):
    """Vértices do muro como no relatório: origem no canto de cima da face de trás."""
    x0 = c["bp"] + c["t"]
    p = [(0, 0), (-c["t"], 0), (-c["t"], c["Hp"]), (-x0, c["Hp"]), (-x0, c["H"]), (c["B"] - x0, c["H"]), (c["B"] - x0, c["Hp"]),
         (c["tb"] - c["t"], c["Hp"])]
    if c["n2"]:
        z = c["Hb"] - c["n2"] * c["h_bloco"]
        p += [(0, z), (c["tb"] - c["t"], z)]
    if c["dente"]:
        x = c["B"] - x0 - c["x3"]
        p += [(x, c["H"] + c["dente"]), (x - c["x2"], c["H"] + c["dente"])]
    return p


def conferir_entrada(c, r):
    """Se o Copy data falhar, o GEO5 cola o que copiou antes: o relatório tem de ser deste muro."""
    if sorted(set(r["solos"])) != sorted(cm["nome"] for cm in c["camadas"]):
        raise G.ErroGeo5(f"O Masonry Wall recebeu outros solos: {r['solos']}")
    z0 = min((b for _, b in r["pontos"]), default=0.0)     # no terreno por pontos, z = 0 é o começo do terreno
    r["pontos"] = [(a, b - z0) for a, b in r["pontos"]]
    falta = [p for p in _contorno(c) if not any(abs(a - p[0]) < 0.0101 and abs(b - p[1]) < 0.0101 for a, b in r["pontos"])]
    if falta:
        raise G.ErroGeo5(f"O Masonry Wall ficou com outra geometria: {r['pontos']}; faltam {falta}")


# ------------------------------------------------------------------ comparação
def comparar(c, r, g):
    """Linhas [grandeza, manual, GEO5, diferença] com as mesmas hipóteses do GEO5 e os avisos."""
    e, j = r["est"], r["juntas"][0]
    b = e["casos_base"][-1]                         # com a sobrecarga sobre o talão, como o GEO5
    # convenções do GEO5: o empuxo da frente é descontado do empuxo atrás; entra a terra sobre a ponta e não entra o peso
    # da água sobre o talão (o GEO5 usa o peso submerso da terra e ainda desconta a subpressão)
    hf = max(c["D"] - c["hs"], 0.0) if c["frente"] != "nenhuma" else 0.0
    ha = max(c["Hp"] - c["zw"], 0.0) if c["zw"] is not None else 0.0
    mais = [(b["Q"], c["B"] - c["bt"] / 2), (K.camada(c, c["H"] - c["D"] / 2)["gamma"] * hf * c["bp"] if hf else 0.0, c["bp"] / 2),
            (-K.GAMMA_W * ha * c["bt"], c["B"] - c["bt"] / 2)]
    soma, msoma = sum(w for w, _ in mais), sum(w * x for w, x in mais)
    Mres, Mt = e["M_res"] - e["Mf"] + msoma, e["M_tomb"] - e["Mf"]
    N, F = e["N"] + soma, e["empuxo"]["F"] - e["Pf"]
    Hres = N * K.math.tan(K.math.radians(c["psi"])) + c["a"] * (c["B"] - 2 * abs((c["B"] / 2 - (Mres - Mt) / N)))
    exc = c["B"] / 2 - (Mres - Mt) / N
    sigma = N / (c["B"] - 2 * abs(exc))
    itens = [("Empuxo horizontal sobre o muro (kN/m)", F, g["Hact"], 2), ("Força vertical na base N (kN/m)", N, g["N"], 2),
             ("Força resistente ao deslizamento (kN/m)", Hres, g["Hres"], 2),
             ("FS ao tombamento", Mres / Mt, g["FS_o"], 2), ("FS ao deslizamento", Hres / F, g["FS_s"], 2),
             ("Excentricidade e/B", abs(exc) / c["B"], abs(g["e_rel"]) if g["e_rel"] is not None else None, 3),
             ("Tensão na base (kPa)", sigma, g["sigma"], 2)]
    if c["R"]:
        itens.append(("FS da capacidade de carga", c["R"] / sigma, g["FS_b"], 2))
    if c["empuxo_parede"] == "repouso" or c["empuxo"] == "repouso":
        itens += [("Junta 1: normal N (kN/m)", j["N"], g["NRd"][1], 2), ("Junta 1: momento M (kN·m/m)", j["M"] + j["dM"] + j["M2"], g["MRd"][1], 2),
                  ("Junta 1: cortante V (kN/m)", j["V"], g["VRd"][1], 2)]
    itens += [("Junta 1: momento resistente MRd (kN·m/m)", j["M_Rd"], g["MRd"][0], 2), ("Junta 1: cortante resistente VRd (kN/m)", j["V_Rd"], g["VRd"][0], 2)]
    f = lambda v, n: "–" if v is None else f"{v:.{n}f}".replace(".", ",").replace("-", "−")      # noqa: E731
    linhas = [[n, f(a, k), f(x, k), "–" if x in (None, 0) else f(100 * (a - x) / x, 1) + "%"] for n, a, x, k in itens]
    avisos = []
    if abs(c["gamma_M"] - 1.8) > 1e-9:
        avisos.append("O GEO5 usa sempre γM = 1,8 para a alvenaria, e o cálculo manual usou outro valor.")
    if ha:
        avisos.append("Nesta tabela, o peso da água sobre o talão foi retirado do cálculo manual, porque o GEO5 não o conta. Nas "
                      "verificações da memória ele entra, e os fatores de segurança com água saem maiores que os do GEO5.")
    if c["frente"] != "nenhuma":
        avisos.append("Nesta tabela, como no GEO5, o empuxo da frente é descontado do empuxo atrás do muro e a terra sobre a ponta entra "
                      "no peso. Nas verificações da memória, o empuxo da frente soma na resistência e essa terra não entra.")
        if c["dente"]:
            avisos.append("O GEO5 conta o empuxo da frente até o fundo do dente, e o cálculo manual, só até o fundo da sapata.")
    return linhas, avisos


def conferir(c, r, destino, pasta_exe=None, log=print):
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    pasta = {"pasta": pasta_exe} if pasta_exe else {}
    base = c["H"] + c["dente"]
    xml = gerar_xml({"nome": c["nome"], "camadas": c["camadas"], "q": c["q"], "zw": 1e6, "L": base, "H": base}, destino / "perfil_entrada.xml")
    fotos = {}
    with trava(log=log):
        sc = G.Geo5("sheeting_check", log=log, **pasta)
        try:
            sc.abrir()
            sc.importar_xml(xml)
            sc.copiar_dados()
        finally:
            sc.fechar()
        g = G.Geo5("masonry_wall", log=log, **pasta)

        def foto(nome):
            try:
                im = tirar_foto(g.main.handle)
                arq = destino / f"geo5_{nome}.png"
                im.crop((8, 8, im.width - 8, im.height - 8)).save(arq)
                fotos[nome] = str(arq)
            except Exception as e:  # noqa: BLE001
                log(f"  (print {nome} não saiu: {e})")
        try:
            g.abrir()
            g.colar_dados_novo()
            log("Preenchendo o muro no Masonry Wall")
            t = Tela(g)
            preencher(t, c)
            t.quadro("Geometry")
            foto("geometria")
            analises(t, c, foto)
            try:
                g.salvar_como(destino / "masonry_wall.grm")
            except Exception as e:  # noqa: BLE001
                log(f"  (projeto do Masonry Wall não salvo: {e})")
            arq = g.exportar_relatorio(destino / "masonry_wall_relatorio.txt")
        except Exception:
            foto("erro")
            for i, w in enumerate(w for w in g.janelas() if w.is_visible() and w.handle != g.main.handle and w.class_name() != "TApplication"):
                try:
                    tirar_foto(w.handle, destino / f"geo5_erro_janela{i}.png")
                    log("  janela aberta: " + "; ".join(f"{x.class_name()} {x.window_text()!r}" for x in [w] + w.descendants())[:1500])
                except Exception:  # noqa: BLE001
                    pass
            raise
        finally:
            g.fechar()
    lido = ler(G.ler_relatorio(arq))
    conferir_entrada(c, lido)
    linhas, avisos = comparar(c, r, lido)
    log("Conferência no GEO5 pronta")
    return {"nota": "Na tabela, o cálculo manual conta a sobrecarga sobre o talão a favor da estabilidade e os esforços da parede não são "
                    "majorados, porque o GEO5 trabalha assim.",
            "linhas": linhas, "avisos": avisos, "lido": lido, "fotos": fotos, "relatorio": str(arq)}
