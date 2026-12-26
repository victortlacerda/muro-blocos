"""Confere o cálculo com contas fechadas feitas à parte."""
import copy, math, sys, unittest
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
from muro import terreno as TER
from muro import calculo as K, caso as C, cunha as Q

BASE = C.ler(R / "testes/caso_base.json")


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

    def test_ponta_sem_alivio(self):
        """Resultante do lado do talão: a ponta fica com a tensão média, não com a menor tensão do trapézio."""
        c = caso(bt=2.5, q=0)
        r = K.calcular(c)
        cb = r["est"]["casos_base"][0]
        self.assertLess(cb["e"], 0)
        self.assertAlmostEqual(r["sapata"]["ponta"]["M"], cb["N"] / c["B"] * c["bp"] ** 2 / 2, 3)

    def test_ponta_e_talao_contra_o_geo5(self):
        """Wall jump check e Wall heel check do Masonry Wall (26/12/2026): (V, M) por metro. O manual nunca fica mais de 1% abaixo."""
        for muda, ponta, talao in (({"bt": 2.5, "q": 0}, (23.45, 5.86), (11.63, 11.73)),
                                   ({**C.ler(R / "exemplos/exemplo_generico.json"), "bp": .3, "bt": 1.6}, (17.44, 2.64), (14.69, 15.09))):
            s = K.calcular(caso(**muda))["sapata"]
            for nome, geo5 in (("ponta", ponta), ("talao", talao)):
                for k, g in zip("VM", geo5):
                    self.assertGreater(s[nome][k] / g, .99, (nome, k)); self.assertLess(s[nome][k] / g, 1.1, (nome, k))

    def test_sapata_equilibrio(self):
        """A diferença entre os cortantes dos dois balanços tem de fechar com a carga da parede."""
        c = caso(q=0); e = K.estabilidade(c); cb = e["casos_base"][0]
        F, M = K._integra(lambda s: K._tensao_linear(cb["N"], cb["e"], c["B"], s), c["B"], 4000)
        self.assertAlmostEqual(F, cb["N"], 2); self.assertAlmostEqual(M / F, cb["x"], 3)

    def test_arranque(self):
        r = K.calcular(caso(empuxo_parede="igual", h=0.3, n_fiadas=10)); H = 2.3; Ka = math.tan(math.radians(29)) ** 2
        self.assertAlmostEqual(r["arranque"]["V"], Ka * (18 * H * H / 2 + 10 * H), 6)
        self.assertAlmostEqual(r["juntas"][0]["h"], 2.0); self.assertIsNone(K.calcular(caso())["arranque"])

    def test_cunha_contra_formulas(self):
        """Cunha: Rankine no terreno horizontal (com q, c' e água) e Coulomb no talude contínuo."""
        c = caso(); c["terreno"] = [(0, 0)]
        p, e = Q.perfil(c, 1.3, 2.8, "ativo"), K.esforcos_empuxo(c, 2.8)
        self.assertAlmostEqual(p["F"] / e["F"], 1, 3); self.assertAlmostEqual(p["M"] / e["M"], 1, 3)
        cam = copy.deepcopy(BASE["camadas"]); cam[0]["c"] = 5
        c = caso(camadas=cam, zw=1.0); c["terreno"] = [(0, 0)]
        p, e = Q.perfil(c, 0, 2.8, "ativo"), K.esforcos_empuxo(c, 2.8)
        self.assertAlmostEqual(p["F"] / e["F_solo"], 1, 1)
        c = caso(q=0); f, b = math.radians(32), math.radians(15); c["terreno"] = [(0, 0), (100, 100 * math.tan(b))]
        Ka = math.cos(f) ** 2 / (1 + math.sqrt(math.sin(f) * math.sin(f - b) / math.cos(b))) ** 2
        p = Q.perfil(c, 0, 2.8, "ativo"); self.assertAlmostEqual(p["F"] / (Ka * 18 * 2.8 ** 2 / 2), 1, 3)
        self.assertAlmostEqual(p["M"] / (p["F"] * 2.8 / 3), 1, 2)

    def test_duas_larguras_e_dente(self):
        c = caso(forma="dois_dente", t2=.39, n2=4, x1=.7, x2=.3, x3=.3); e = K.estabilidade(c)
        P = {n: (w, x) for n, w, x in e["pesos"]}; g = 23
        for n, w, x in (("Parede, trecho de cima", g * .29 * 1.6, .645), ("Parede, trecho de baixo", g * .39 * .8, .695),
                        ("Dente da sapata", g * .3 * .3, 2.19 - .45), ("Terra sobre o degrau da parede", 18 * 1.6 * .1, .84),
                        ("Terra sobre o talão", 18 * 2.4 * 1.3, 1.54)):
            self.assertAlmostEqual(P[n][0], w, 4); self.assertAlmostEqual(P[n][1], x, 4)
        j = K.calcular(c)["juntas"]; self.assertEqual([q["t"] for q in j[:5]], [.39] * 4 + [.29])
        dM = g * .29 * 1.6 * .05 - 18 * 1.6 * .1 * .145
        self.assertAlmostEqual(j[0]["dM"], dM, 4)

    def test_terreno_inclinado_peso_e_sentido(self):
        s = K.estabilidade(caso(terreno_tipo="sobe", ter_d=1 / math.tan(math.radians(20)), ter_s=1 / math.tan(math.radians(20)))); p = K.estabilidade(caso())
        t = math.tan(math.radians(20)); W = {n: w for n, w, _ in s["pesos"]}["Terra sobre o talão"]
        self.assertAlmostEqual(W, 18 * (2.4 * 1.3 + t * 1.3 ** 2 / 2), 2)
        self.assertGreater(s["empuxo"]["F"], p["empuxo"]["F"])
        d = K.estabilidade(caso(terreno_tipo="desce", ter_d=1.5, ter_s=3))
        self.assertLess(d["empuxo"]["F"], p["empuxo"]["F"])

    def test_formas_do_terreno(self):
        v = dict(R=500, ter_d=1.5, ter_s=2, ter_x1=1.5, ter_x2=1.5, ter_x3=1, ter_x4=1, ter_z1=.7, ter_z2=.5, terreno_pts="2 0; 2 -1; 4 -1")
        F = {}
        for t in TER.TIPOS:
            e = K.estabilidade(caso(terreno_tipo=t, **v)); F[t] = e["empuxo"]["F"]
        for t in ("inclinado", "sobe", "plano_sobe", "berma"):
            self.assertGreater(F[t], F["plano"] + .1, t)
        for t in ("desce", "plano_desce"):
            self.assertLess(F[t], F["plano"] - .1, t)

    def test_degrau_e_terreno_rebaixado(self):
        F = {"plano": K.estabilidade(caso())["empuxo"]["F"], "pontos": K.estabilidade(caso(terreno_tipo="pontos", terreno_pts="2 0; 2 -1; 4 -1"))["empuxo"]["F"]}
        # degrau que desce não alivia o empuxo, e o mesmo degrau dado por pontos dá o mesmo resultado
        perto = K.estabilidade(caso(terreno_tipo="parede", ter_x1=2, ter_z1=1))
        self.assertAlmostEqual(perto["empuxo"]["F"], F["plano"], 1)
        self.assertAlmostEqual(F["pontos"], perto["empuxo"]["F"], 6)
        # terreno plano h abaixo do topo: empuxo do muro mais baixo
        q0 = K.estabilidade(caso(q=0, ter_h=.6))["empuxo"]["F"]; q1 = K.estabilidade(caso(q=0))["empuxo"]["F"]
        self.assertAlmostEqual(q0 / q1, (2.2 / 2.8) ** 2, 3)

    def test_junta_contra_relatorio_do_geo5(self):
        # GEO5 2024 Masonry Wall: bloco 290 x 200, 12 fiadas, fk = 12, barras de 20 mm a cada 300 mm, cobrimento de 30 mm
        c = caso(fk=12, c_v=.03, phi_v=20, s_v=.3, h=.3, camadas=[{**BASE["camadas"][0], "espessura": 3.1}, BASE["camadas"][1]])
        j = K.juntas(c, K._empuxos_parede(c))[0]
        for v, g, tol in ((j["N"], 16.00, .02), (j["M"], 32.99, .06), (j["V"], 35.62, .05), (j["M_Rd"], 98.79, .3)):
            self.assertAlmostEqual(v, g, delta=tol)

    def test_talude_mais_ingreme_que_phi(self):
        with self.assertRaises(C.ErroCaso):
            caso(terreno_tipo="inclinado", ter_s=1.2)

    def test_terreno_que_desce_contra_relatorio_do_geo5(self):
        """Terreno que desce 0,75 m em 1,50 m: o GEO5 deu Hact 20,32, N 86,94, FS 1,91 e 5,10, M 29,08 e V 30,74."""
        c = caso(terreno_tipo="desce", ter_d=1.5, ter_s=2); r = K.calcular(c); e, j = r["est"], r["juntas"][0]
        self.assertLess(e["delta"], 0); self.assertAlmostEqual(e["empuxo"]["F"] / 20.32, 1, delta=.13)
        self.assertLess(e["FS_desl"], 1.91); self.assertLess(e["FS_tomb"], 5.10)
        self.assertAlmostEqual(j["M"] / 29.08, 1, 1); self.assertAlmostEqual(j["V"] / 30.74, 1, 1)

    def test_retas_do_terreno_contra_relatorios_do_geo5(self):
        """Envoltória das retas no plano do talão: Rankine no terreno reto e Hact e FS dos relatórios do GEO5."""
        c = caso(terreno_tipo="inclinado", ter_s=1e6); r = K.retas.talao(c, c["terreno"])
        self.assertAlmostEqual(r["F"], K.esforcos_empuxo(c, 2.8)["F"], 1); self.assertAlmostEqual(r["Fv"], 0, 1)
        for v, H, tol in ((dict(terreno_tipo="sobe", ter_d=2, ter_s=2), 46.62, .01), (dict(terreno_tipo="desce", ter_d=1.5, ter_s=2), 20.32, .01),
                          (dict(terreno_tipo="pontos", ter_h=.2, terreno_pts="1 -0,2; 3 0,6; 6 0,6", t=.24, c_v=.04), 34.18, .01)):
            c = caso(**v); self.assertLess(abs(K.retas.talao(c, c["terreno_empuxo"])["F"] / H - 1), tol)
        e = K.estabilidade(c)                    # sem a sobrecarga sobre o talão; o GEO5, com ela, deu FS 1,38 e 4,00
        self.assertEqual(e["metodo"], "retas"); self.assertLess(e["FS_desl"], 1.38); self.assertLess(e["FS_tomb"], 4.0)

    def test_pontos_alinhados_nao_mudam_o_empuxo(self):
        """Um ponto a mais no meio de uma reta do terreno não pode mudar o resultado."""
        r = [K.retas.talao(c, c["terreno_empuxo"]) for c in (caso(terreno_tipo="pontos", terreno_pts=p) for p in (
            "1 0,5; 2 0,5; 4 1; 8 1", "0,5 0,25; 1 0,5; 1,5 0,5; 2 0,5; 3 0,75; 4 1; 6 1; 8 1"))]
        for k in ("F", "M", "Fv", "Mv"):
            self.assertAlmostEqual(r[0][k], r[1][k], 6)

    def test_descida_que_termina_sobre_o_talao(self):
        """A terra mais alta sobre o talão conta: δ < 0 e E maior que o de um terreno todo rebaixado."""
        e = K.estabilidade(caso(terreno_tipo="desce", ter_d=.8, ter_s=1.6))
        self.assertLess(e["delta"], -5); self.assertGreater(e["empuxo"]["F"], K.coef(caso()["camadas"][0], "ativo") * (9 * 2.3 ** 2 + 23) * 1.05)

    def test_empuxo_inclinado_contra_rankine(self):
        """Talude contínuo: com δ = β, a cunha dá Rankine, e o δ achado pelo programa é o próprio β."""
        s = 1 / math.tan(math.radians(20)); c = caso(terreno_tipo="inclinado", ter_s=s, q=0)
        cb, cf = math.cos(math.radians(20)), math.cos(math.radians(32)); r = math.sqrt(cb ** 2 - cf ** 2)
        e = K._estabilidade(c, "cunha"); h = 2.8 + 1.3 / s
        self.assertAlmostEqual(e["delta"], 20, 2)
        self.assertAlmostEqual(e["empuxo"]["F"] / (18 * h * h / 2 * cb ** 2 * (cb - r) / (cb + r)), 1, 3)

    def test_campos_vazios_viram_erro(self):
        for k in ("fk", "psi", "gamma_M"):
            with self.assertRaises(C.ErroCaso):
                caso(**{k: None})
        with self.assertRaises(C.ErroCaso):
            caso(frente="passivo")


if __name__ == "__main__":
    unittest.main()
