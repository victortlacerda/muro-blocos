"""Confere o cálculo com contas fechadas feitas à parte."""
import copy, math, sys, unittest
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
from muro import calculo as K, caso as C

BASE = C.ler(R / "exemplos/exemplo_generico.json")


def caso(**k):
    d = copy.deepcopy(BASE); d.update(k); return C.normalizar(d)


class T(unittest.TestCase):
    def test_empuxo_fechado(self):
        c = caso(); H, Ka = 2.8, math.tan(math.radians(45 - 16)) ** 2
        e = K.esforcos_empuxo(c, H)
        self.assertAlmostEqual(e["F"], Ka * (18 * H * H / 2 + 10 * H), 6)
        self.assertAlmostEqual(e["M"], Ka * (18 * H ** 3 / 6 + 10 * H * H / 2), 6)

    def test_estabilidade_fechada(self):
        c = caso(); e = K.estabilidade(c); B = .5 + .29 + 1.3
        W = [(23 * .29 * 2.4, .645), (23 * B * .4, B / 2), (18 * 2.4 * 1.3, B - .65)]
        N, M = sum(w for w, _ in W), sum(w * x for w, x in W)
        self.assertAlmostEqual(e["N"], N, 6)
        self.assertAlmostEqual(e["FS_tomb"], M / e["empuxo"]["M"], 6)
        self.assertAlmostEqual(e["FS_desl"], N * math.tan(math.radians(24)) / e["empuxo"]["F"], 6)

    def test_agua_e_coesao_contra_integracao_numerica(self):
        cam = copy.deepcopy(BASE["camadas"]); cam[0]["espessura"] = 1.5; cam[0]["c"] = 6
        c = caso(camadas=cam, zw=1.0, subpressao="sim", q=0); n = 200000; h = 2.8; F = M = 0
        for i in range(n):
            z = (i + .5) * h / n; p = K.empuxo(c, z) + 10 * max(z - 1, 0); F += p * h / n; M += p * (h - z) * h / n
        e = K.esforcos_empuxo(c, h)
        self.assertAlmostEqual(e["F"], F, 3); self.assertAlmostEqual(e["M"], M, 3)
        self.assertAlmostEqual(K.estabilidade(c)["U"], 10 * 1.8 * c["B"] / 2, 6)

    def test_flexao_equilibrio_por_fibras(self):
        c = caso()
        for N in (0.0, 15.0, 200.0):
            r = K.resistencia_flexao(c, N); n = 20000; x = r["x"]; C_ = M = 0
            for i in range(n):
                y = (i + .5) * x / n; ep = r["eps_m"] * (x - y) / x
                s = r["fd"] * (1 - (1 - ep / 2) ** 2 if ep < 2 else 1); C_ += s * x / n; M += s * (c["t"] / 2 - y) * x / n
            T_ = r["As"] * r["sigma_s"]
            self.assertAlmostEqual(C_ - T_, N, 1); self.assertAlmostEqual(M + T_ * (c["d_v"] - c["t"] / 2), r["M_Rd"], 1)

    def test_sapata_equilibrio(self):
        """A diferença entre os cortantes dos dois balanços tem de fechar com a carga da parede."""
        c = caso(q=0); e = K.estabilidade(c); cb = e["casos_base"][0]
        F, M = K._integra(lambda s: K._tensao_linear(cb["N"], cb["e"], c["B"], s), c["B"], 4000)
        self.assertAlmostEqual(F, cb["N"], 2); self.assertAlmostEqual(M / F, cb["x"], 3)

    def test_arranque(self):
        r = K.calcular(caso(h=0.3, n_fiadas=10)); H = 2.3; Ka = math.tan(math.radians(29)) ** 2
        self.assertAlmostEqual(r["arranque"]["V"], Ka * (18 * H * H / 2 + 10 * H), 6)
        self.assertAlmostEqual(r["juntas"][0]["h"], 2.0); self.assertIsNone(K.calcular(caso())["arranque"])

    def test_campos_vazios_viram_erro(self):
        for k in ("fk", "psi", "gamma_M"):
            with self.assertRaises(C.ErroCaso):
                caso(**{k: None})
        with self.assertRaises(C.ErroCaso):
            caso(frente="passivo")


if __name__ == "__main__":
    unittest.main()
