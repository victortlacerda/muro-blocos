"""Programa do PLAXIS sem o PLAXIS: modelo, leitura e verificações contra o cálculo analítico, com o plxscripting falso."""
import copy, json, sys, tempfile, unittest
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R / "testes/fakes")]
from plxscripting import easy
from muro import calculo as K, terreno as T
from muro.caso import ErroCaso
from muro.plaxis import entrada as E, extrair as X, modelo as M, verificar as V

BASE = json.loads((R / "exemplos/exemplo_plaxis.json").read_text("utf-8"))
TER = dict(ter_d=1.5, ter_s=2, ter_x1=1.5, ter_x2=1.5, ter_x3=1, ter_x4=1, ter_z1=.7, ter_z2=.5, terreno_pts="2 0; 2 -1; 4 -1")
FORMAS = dict(t2=.39, n2=4, x1=.7, x2=.3, x3=.3)


def caso(**k):
    d = copy.deepcopy(BASE); d.update({"D": 0, "q": 0, **k}); return E.normalizar(d)


def campo_analitico(c, sinal=1):
    """Tensões do cálculo analítico (Rankine) no contorno do muro."""
    m = K.calcular(c); e = m["est"]; b = next(q for q in e["casos_base"] if q["Q"] == c["q"] * c["bt"]) if c["q"] else e["casos_base"][0]
    u = lambda z: 10 * max(z - c["zw"], 0) if c["zw"] is not None else 0      # noqa: E731
    U = e["U"]
    def campo(k, x, y, tg):
        z = -y
        if tg[1] < 0: p = K.empuxo(c, z); return p + u(z), p, 0.0                                       # faces de trás
        if tg[0] > 0: p = K.sigma_v(c, z); return p + u(z), p, 0.0                                     # em cima do talão
        p = K._tensao_linear(b["N"], b["e"], c["B"], x); w = 2 * U / c["B"] * x / c["B"]                # base
        return p + w, p, -sinal * e["empuxo"]["F"] / c["B"]
    return campo


def rodar(c, sinal=1):
    """Roda no PLAXIS falso, com as tensões do cálculo analítico no contorno do muro."""
    m = K.calcular(c); easy.CAMPO = campo_analitico(c, sinal)
    with tempfile.TemporaryDirectory() as t:
        s_i, g_i = easy.new_server(password="x"); k = M.montar_caso(c, "MC", "caso")
        info = M.rodar_caso(s_i, g_i, k, t); assert info["ok"], info.get("erro")
        r = X.extrair_caso(s_i, g_i, "x", str(Path(t) / "caso"))
    return m, r, V.quadro(c, r), g_i


class P(unittest.TestCase):
    def test_geometria_sem_vazios_nem_sobreposicao(self):
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        for t in T.TIPOS:
            for f in ("simples", "dente", "dois", "dois_dente"):
                k = M.montar_caso(caso(**TER, **FORMAS, terreno_tipo=t, forma=f, D=.6, ter_h=.1), "MC", "x")
                ps = [Polygon(r["pts"]) for r in k["regioes"]]; U = unary_union(ps)
                self.assertAlmostEqual(sum(p.area for p in ps), U.area, 4, (t, f)); self.assertEqual(U.geom_type, "Polygon", (t, f)); self.assertFalse(U.interiors, (t, f))
                self.assertTrue(all(i["etapa"] is not None for i in k["interfaces"] if i["papel"] == "tras"))
                self.assertEqual(bool(k["apoios"]), t in ("parede", "sobe_parede", "pontos"))

    def test_base_e_juntas_contra_o_calculo_analitico(self):
        for sinal in (1, -1):
            m, r, v, _ = rodar(caso(), sinal); e, f = m["est"], v["fases"][-1]; b = f["base"]
            self.assertLess(f["residuo_rel"], .005); self.assertFalse(v["avisos"])
            self.assertAlmostEqual(b["H"] / e["empuxo"]["F"], 1, 2); self.assertAlmostEqual(b["N"] / e["N"], 1, 2)
            self.assertAlmostEqual(b["e"], e["base"]["e"], 2); self.assertAlmostEqual(b["FS_desl"] / e["FS_desl"], 1, 2)
            for j, q in zip(m["juntas"], f["juntas"]):
                self.assertAlmostEqual(j["N"], q["N"], 1); self.assertAlmostEqual(j["V"], q["V"], 1); self.assertAlmostEqual(j["Md"], q["Md"], 1)
            c = caso(); w = c["gamma_muro"] * c["hs"] * c["bp"]           # o manual não desconta o peso próprio da ponta
            for n, dV in (("ponta", w), ("talao", 0)):
                self.assertAlmostEqual((f["sapata"][n]["M"] + dV * c["bp"] / 2) / m["sapata"][n]["M"], 1, 1); self.assertAlmostEqual((f["sapata"][n]["V"] + dV) / m["sapata"][n]["V"], 1, 1)

    def test_sobrecarga_duas_larguras_dente_e_agua(self):
        c = caso(q=10, forma="dois", t2=.39, n2=4, zw=1.2, zwf=2.4); m, r, v, g = rodar(c); f = v["fases"][-1]; e = m["est"]
        self.assertAlmostEqual(f["base"]["U"] / e["U"], 1, 2); self.assertAlmostEqual(f["base"]["H"] / e["empuxo"]["F"], 1, 2)
        for j, q in zip(m["juntas"], f["juntas"]):
            self.assertAlmostEqual(j["V"], q["V"], 1); self.assertEqual(j["t"], q["t"])
        self.assertEqual(g.niveis["InitialPhase"][0][1], -2.4); self.assertEqual(len([x for x in g.niveis]), 2)
        c = caso(forma="dente", x1=.7, x2=.3, x3=.3); m, r, v, g = rodar(c)
        self.assertEqual(g.troca, [("Soil_" + str(next(i for i, q in enumerate(r["caso"]["regioes"], 1) if q["papel"] == "dente")), "Phase_1", "Concreto")])

    def test_sobrecarga_passa_pelos_vertices_do_solo(self):
        """Num talude, a linha da carga tem de ser partida onde as camadas de aterro encontram a superfície."""
        import math
        c = E.normalizar({**json.loads((R / "exemplos/exemplo_plaxis.json").read_text("utf-8")), "terreno_tipo": "sobe", "ter_d": 2, "ter_s": 2.5, "bt": 1.8})
        k = M.montar_caso(c, "MC", "t")
        self.assertGreater(len(k["cargas"]), 2)
        pontas = {q[e] for q in k["cargas"] for e in "ab"}
        for r in (r for r in k["regioes"] if r["papel"] == "aterro"):
            for x, y in r["pts"]:
                if any(q["a"][0] <= x <= q["b"][0] and abs((x - q["a"][0]) * (q["b"][1] - q["a"][1]) - (y - q["a"][1]) * (q["b"][0] - q["a"][0])) < 1e-5 for q in k["cargas"]):
                    self.assertIn((x, y), pontas)
        total = sum(-q["qy"] * math.dist(q["a"], q["b"]) for q in k["cargas"])
        self.assertAlmostEqual(total, c["q"] * (k["terreno"][-1][0] - k["terreno"][0][0]), 3)

    def test_carga_que_nao_avanca_refaz_sem_arc_length(self):
        easy.TRAVA = "Phase_3"
        try:
            _, r, v, _ = rodar(caso(q=10))
        finally:
            easy.TRAVA = None
        self.assertEqual(r["sem_arco"], [r["fases"][2]["nome"]]); self.assertEqual(r["FS"], 1.55)

    def test_ruptura_local_gera_aviso(self):
        c = E.normalizar(json.loads((R / "exemplos/exemplo_plaxis.json").read_text("utf-8")))
        res = {"caso": M.montar_caso(c, "MC", "t"), "FS": 1.6, "fases": []}
        for razao, tem in ((.02, True), (.8, False)):
            q = V.quadro(c, {**res, "mecanismo": {"razao": razao, "ponto_max": (5.0, 0.0)}})
            self.assertEqual(any("ruptura é local" in a for a in q["avisos"]), tem)

    def test_fases_e_leitura(self):
        c = caso(q=10, D=.4); k = M.montar_caso(c, "HS", "x"); n = [f for f, _ in M.fases_previstas(k)]
        self.assertEqual(n[1:3] + n[-2:], ["F01_muro", "F02_solo_frente", f"F{len(n) - 2:02d}_sobrecarga", f"F{len(n) - 1:02d}_safety"])
        m, r, v, _ = rodar(caso(q=10)); f = r["fases"][-1]; i = len(r["fases"])
        self.assertAlmostEqual(f["muro"]["giro"], .0002 * i, 5); self.assertAlmostEqual(f["muro"]["ux_topo"], -.001 * i - .0006 * i, 5)
        self.assertEqual(r["FS"], 1.55); self.assertEqual(len(r["curva_msf"]["msf"]), 20)
        self.assertAlmostEqual(sum(q["qy"] for q in r["caso"]["cargas"]), -10, 6)

    def test_entradas_invalidas(self):
        for k in (dict(E_alv=None), dict(zw=1.0, zwf=None), dict(zw=1.0, zwf=.5), dict(zw=1.0, zwf=1.5), dict(malha="x"), dict(D=9), dict(modelo_solo="HS", hs_m=None)):
            with self.assertRaises(ErroCaso, msg=k):
                caso(**k)


if __name__ == "__main__":
    unittest.main()
