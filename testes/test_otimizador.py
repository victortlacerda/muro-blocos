"""Otimizador: faixas, critérios, consumo conferido à mão e independência do resto do programa."""
import math, re, sys, unittest
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
from muro import calculo as K, caso as C, otimizador as O

BASE = C.ler(R / "exemplos/exemplo_generico.json")
FX = {"bt": {"min": "1,2", "max": "1,8", "passo": "0,3"}, "hs": {"min": .4, "max": .5, "passo": .1}, "phi_v": {"lista": "10; 12,5; 16"}}


class T(unittest.TestCase):
    def test_faixas(self):
        self.assertEqual(O.valores("bt", FX["bt"]), [1.2, 1.5, 1.8])
        self.assertEqual(O.valores("phi_v", FX["phi_v"]), [10, 12.5, 16])
        self.assertEqual(O.valores("bt", {"min": "", "max": "", "passo": ""}), [])
        for k, f in (("bt", {"min": 2, "max": 1, "passo": .1}), ("bt", {"min": 1, "max": 2}), ("bt", {"min": 1}), ("hs", {"min": 0, "max": .4, "passo": .1}),
                     ("bt", {"min": 1, "max": 2, "passo": .0001}), ("phi_v", {"lista": "a"}), ("n2", {"min": 1, "max": 2, "passo": .5})):
            with self.assertRaises(C.ErroCaso):
                O.valores(k, f)
        for p in ({}, {"faixas": {"bt": {"min": 1, "max": 1}}}, {"faixas": {"t2": {"lista": "0,3;0,4"}}}, {"faixas": FX, "precos": {"aco": 9}}):
            with self.assertRaises(C.ErroCaso):
                O.preparar(BASE, p)

    def test_consumo_a_mao(self):
        q = O.consumo(C.normalizar(BASE))
        self.assertAlmostEqual(q["alvenaria"], .29 * 2.0); self.assertAlmostEqual(q["concreto"], (.5 + .29 + 1.4) * .4)
        self.assertAlmostEqual(q["terra"], 1.4 * 2.0)
        a = math.pi * .0125 ** 2 / 4 * 7850       # kg/m da barra
        self.assertAlmostEqual(q["aco"], a * ((2.4 - .05 - .03) / .2 + 2 * (2.19 - .10) / .15), 6)

    def test_busca_igual_ao_calculo_direto(self):
        r = O.buscar(BASE, {"faixas": FX})
        self.assertEqual(r["combinacoes"], 18); self.assertEqual(r["passam"] + r["reprovadas"] + r["sem_calculo"], 18)
        n = 0
        for bt in (1.2, 1.5, 1.8):
            for hs in (.4, .5):
                for phi in (10, 12.5, 16):
                    n += K.calcular(C.normalizar({**BASE, "bt": bt, "hs": hs, "phi_v": phi}))["ok"]
        self.assertEqual(r["passam"], n)
        fr = r["fronteira"]
        for a, b in zip(fr, fr[1:]):
            self.assertLess(a["custo"], b["custo"]); self.assertLess(a["folga"], b["folga"])
        self.assertAlmostEqual(fr[0]["custo"], min(p[0] for p in r["pontos"])); self.assertAlmostEqual(fr[-1]["folga"], max(p[1] for p in r["pontos"]))
        for o in fr:                          # a opção, posta na entrada, dá o mesmo resultado
            q = K.calcular(C.normalizar({**BASE, **o["medidas"]}))
            self.assertTrue(q["ok"])
            for x, y in zip(q["quadro"], o["quadro"]):
                self.assertAlmostEqual(x["valor"], y["valor"], 9)

    def test_memoria_nao_muda_o_empuxo_em_terreno_inclinado(self):
        d = {**BASE, "terreno_tipo": "inclinado", "ter_s": 4, "q": 0}
        memo = {}
        O.avaliar(d, {"bp": .7}, memo); n = len(memo)
        a, b = O.avaliar(d, {"bp": .4}, memo), O.avaliar(d, {"bp": .4})
        self.assertEqual(len(memo), n)        # a ponta não muda o plano do empuxo
        for x, y in zip(a["quadro"], b["quadro"]):
            self.assertAlmostEqual(x["valor"], y["valor"], 9)

    def test_verificacao_que_nao_muda_fica_fora_da_folga(self):
        r = O.buscar(BASE, {"faixas": {"bt": {"min": 1.4, "max": 1.8, "passo": .2}}})
        self.assertNotIn("Cisalhamento da parede, Vd/VRd", r["mudam"]); self.assertIn("Deslizamento na base", r["mudam"])
        self.assertTrue(all(o["governa"] in r["mudam"] for o in r["fronteira"]))

    def test_equilibrada(self):
        f = lambda *p: [{"custo": a, "folga": b} for a, b in p]      # noqa: E731
        self.assertIsNone(O.equilibrada(f((1, 0), (2, 1))))
        self.assertEqual(O.equilibrada(f((1, 0), (1.2, .8), (1.6, .9), (2, 1)))["custo"], 1.2)
        self.assertEqual([o["custo"] for o in O.fronteira(f((2, .5), (1, .2), (1.5, .1), (3, .5), (2.5, .9)))], [1, 2, 2.5])

    def test_precos(self):
        r = O.buscar(BASE, {"faixas": FX, "precos": {"alvenaria": "900", "concreto": "700", "aco": "9,5", "terra": ""}})
        o = r["fronteira"][0]
        self.assertAlmostEqual(o["custo"], 900 * o["consumo"]["alvenaria"] + 700 * o["consumo"]["concreto"] + 9.5 * o["consumo"]["aco"])

    def test_solo_da_frente_acompanha_a_sapata(self):
        d = {**BASE, "frente": "repouso", "D": .8}
        self.assertAlmostEqual(O.entrada_da_opcao(d, {"hs": .5})["D"], .9)
        self.assertEqual(O.avaliar(d, {"hs": .5})["medidas"]["D"], .9)
        self.assertNotIn("D", O.avaliar(d, {"bt": 1.5})["medidas"])

    def test_nada_passa(self):
        r = O.buscar(BASE, {"faixas": {"bt": {"min": .2, "max": .3, "passo": .1}}})
        self.assertEqual((r["passam"], r["fronteira"]), (0, [])); self.assertTrue(r["reprovas"] or r["motivos"])

    def test_programa_nao_depende_do_modulo(self):
        """Só o servidor cita o otimizador, e só quando a tela pede."""
        for p in (R / "muro").glob("*.py"):
            t = p.read_text(encoding="utf-8")
            if not p.name.startswith("otimizador") and p.name != "servidor.py":
                self.assertNotIn("otimizador", t, p.name)
        s = (R / "muro/servidor.py").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"^(from|import) .*otimizador", s, re.M))
        self.assertNotIn("otimizador", (R / "interface/app.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
