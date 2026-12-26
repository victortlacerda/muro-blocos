"""Botão "Verificar estabilidade global", sem abrir o Slide. Cada modelo é gravado, lido de volta e conferido com a geometria do muro."""
import copy, math, sys, tempfile, unittest
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import slide_global as SG
from slide_global import abrir, arquivo as A, modelo as M, opcoes
from shapely.geometry import Polygon
from muro import caso as C, cunha, otimizador as O, para_slide as PS, terreno as T

BASE = C.ler(R / "exemplos/exemplo_generico.json")
TMP = Path(tempfile.mkdtemp(prefix="slide_blocos_"))
OP = opcoes.normalizar({}, [])
TER = {"ter_d": 2, "ter_s": 2.5, "ter_x1": 1, "ter_x2": 2, "ter_x3": .8, "ter_x4": 2, "ter_z1": .8, "ter_z2": .6, "terreno_pts": "1 0; 3 0,8; 6 0,8"}
FORMA = {"t2": .39, "n2": 3, "x1": .7, "x2": .3, "x3": .2}


def modelo(resp=None, **k):
    d = {**copy.deepcopy(BASE), **k}
    resp = {"D_frente": 0, **(resp or {})}
    assert not PS.pendencias(d, resp), PS.pendencias(d, resp)
    slim, m = SG.gerar(PS, d, OP, resp, TMP)            # gravar() lê o arquivo de volta e confere cada valor
    return d, m, A.ler(slim)


def area(m, k):
    return sum(Polygon(r["aneis"][0], r["aneis"][1:]).area for r in m["geo"]["regioes"] if r["material"] == k)


class S(unittest.TestCase):
    def confere(self, d, m):
        c = C.normalizar(d); q = O.consumo(c); x0 = c["bp"] + c["t"]
        self.assertAlmostEqual(area(m, "MURO"), q["alvenaria"] + q["concreto"], 5)
        for x in (.6, 2.3, 4.1, 5.5):                    # o terreno do modelo é o do programa
            self.assertAlmostEqual(M._y(m["geo"]["terreno_pts"], x0 + x), cunha.y_terreno(c["terreno"], x), 5)
        f = m["forcas"]; self.assertAlmostEqual(sum(a["q"] * math.dist((a["x1"], a["y1"]), (a["x2"], a["y2"])) for a in f), c["q"] * (m["contorno"][2] - x0), 3)
        self.assertEqual(m["avisos"], [])

    def test_formas_do_muro(self):
        for f in C.FORMAS:
            with self.subTest(f):
                d, m, l = modelo(forma=f, **FORMA); self.confere(d, m)
                self.assertEqual(M.no_material(m, .6, -1), "MURO"); self.assertEqual(M.no_material(m, .6, -2.2), "MURO")
                if "dente" in f:
                    self.assertEqual(M.no_material(m, 2.19 + (.1 if "dois" in f else 0) - .35, -2.6), "MURO")

    def test_terrenos(self):
        for t in T.TIPOS:
            with self.subTest(t):
                d, m, l = modelo(terreno_tipo=t, **TER); self.confere(d, m)

    def test_terreno_abaixo_do_topo_e_do_degrau(self):
        for h in (.4, 1.6):
            d, m, l = modelo(forma="dois", ter_h=h, **FORMA)
            q = O.consumo(C.normalizar(d)); self.assertAlmostEqual(area(m, "MURO"), q["alvenaria"] + q["concreto"], 5)
            self.assertAlmostEqual(M._y(m["geo"]["terreno_pts"], 3), -h)
        self.assertEqual(M.no_material(m, .85, -1.5), "MURO"); self.assertAlmostEqual(m["forcas"][0]["x1"], .89)

    def test_solo_na_frente(self):
        for D, dentro, fora in ((0, None, -2.0), (.3, None, -2.0), (.8, "S1", -1.5)):
            _, m, _ = modelo({"D_frente": D}); self.assertAlmostEqual(m["geo"]["terreno_pts"][0][1], D - 2.4)
            self.assertEqual(M.no_material(m, .25, -1.8), dentro); self.assertIsNone(M.no_material(m, .25, fora + .01))
        _, m, _ = modelo(frente="passivo", D=.8); self.assertAlmostEqual(m["geo"]["terreno_pts"][0][1], -1.6)
        with self.assertRaises(ValueError):
            modelo({"D_frente": 3})

    def test_agua(self):
        d = {**BASE, "zw": 1.0}
        p = PS.pendencias(d, {"D_frente": 0}); self.assertEqual([(x["id"], x["sugestao"]) for x in p], [("na_frente", 2.4)])
        for zw, x in ((1.0, .79), (2.2, 2.19)):
            _, m, l = modelo({"na_frente": "2,4"}, zw=zw)
            self.assertEqual(m["geo"]["na_pts"][0][1], -2.4); self.assertEqual(m["geo"]["na_pts"][-1][1], -zw)
            self.assertIn((x, -zw), [(round(a, 3), b) for a, b in m["geo"]["na_pts"]])
        self.assertFalse(modelo()[1]["geo"]["na"])

    def test_campos_que_faltam(self):
        d = copy.deepcopy(BASE)
        for k in ("FS_tomb", "fk", "psi", "phi_v", "c_v", "e_max", "R"):
            d[k] = None                                   # o Slide não usa
        d["camadas"][0].update(E=None, nu=None, gamma_sat=None)
        self.assertEqual([p["id"] for p in PS.pendencias(d, {})], ["D_frente"])
        a, b = SG.gerar(PS, d, OP, {"D_frente": 0}, TMP)[1], modelo()[1]
        self.assertEqual(a["geo"]["regioes"], b["geo"]["regioes"])
        d.update(bt=None, zw=1, frente="repouso"); d["camadas"][0]["phi"] = ""
        self.assertEqual([p["id"] for p in PS.pendencias(d, {})], ["bt", "camadas.0.phi", "camadas.0.gamma_sat", "D", "na_frente"])

    def test_pedido_da_tela(self):
        chamadas, orig = [], abrir.subprocess.Popen
        abrir.subprocess.Popen = lambda *a, **k: chamadas.append(a)
        try:
            exe = TMP / "Slide.exe"; exe.write_bytes(b"")
            self.assertEqual(SG.atender({"caso": BASE}, PS, TMP)["pendencias"][0]["id"], "D_frente")
            r = SG.atender({"caso": BASE, "acao": "abrir", "respostas": {"D_frente": 0}, "opcoes": {"exe": str(exe)}}, PS, TMP)
            self.assertTrue(r["aberto"]); self.assertEqual(chamadas[0][0], [str(exe), r["arquivo"]]); self.assertIsNone(r["FS_manual"])
        finally:
            abrir.subprocess.Popen = orig


if __name__ == "__main__":
    unittest.main()
