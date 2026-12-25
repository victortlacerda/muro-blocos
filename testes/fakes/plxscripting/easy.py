"""plxscripting falso: guarda os comandos usados em muro/plaxis e devolve resultados em equilíbrio, calculados pelo teste.
Serve para conferir o fluxo (montar, calcular, ler, verificar) sem o PLAXIS. Os números não são do PLAXIS."""
from pathlib import Path

LOG = []
TRAVA = None        # nome da fase que para com LogInfo 103 enquanto o Arc-length control estiver ligado
CAMPO = None        # o teste define: função (fase, x, y, tangente) -> (tensão total, efetiva, cisalhamento), compressão positiva


class Obj:
    def __init__(self, nome, **kw):
        self.__dict__.update(kw, Name=nome)

    def setproperties(self, *a):
        self.__dict__.update(zip(a[::2], a[1::2]))
        LOG.append(("set", self.Name, a))

    def __repr__(self):
        return self.Name


class Phase(Obj):
    def __init__(self, nome):
        super().__init__(nome, Identification=nome, Deform=Obj("Deform"), Reached=Obj("Reached", SumMsf=0.0), CalculationResult="0", LogInfo="0")


class Input:
    def __init__(self):
        self.reset()

    def reset(self):
        self.cont, self.ativos, self.mats, self.niveis, self.troca = {}, {}, [], {}, []
        self.Project = Obj("Project")
        self.SoilContour = Obj("SoilContour", initializerectangular=lambda *a: LOG.append(("contorno", a)))
        self.InitialPhase = Phase("InitialPhase")
        self.InitialPhase.Identification = "Initial phase"
        self.Phases = [self.InitialPhase]
        self.Soils, self.Interfaces, self.LineLoads, self.LineDisplacements = [], [], [], []

    def _novo(self, tipo, col=None, **kw):
        self.cont[tipo] = self.cont.get(tipo, 0) + 1
        o = Obj(f"{tipo}_{self.cont[tipo]}", **kw)
        if col is not None:
            col.append(o)
        return o

    def setproperties(self, *a): LOG.append(("global", a))
    def soilmat(self): return self._novo("SoilMat", self.mats)
    def gotostructures(self): pass
    def gotoflow(self): pass
    def gotomesh(self): pass
    def gotostages(self): pass
    def polygon(self, *p): return [self._novo("Polygon"), self._novo("Soil", self.Soils, pts=p)]
    def _linha(self, tipo, col, a, b): return [self._novo("Point"), self._novo("Point"), self._novo("Line"), self._novo(tipo, col, a=a, b=b)]
    def posinterface(self, a, b): return self._linha("PositiveInterface", self.Interfaces, a, b)
    def lineload(self, a, b): return self._linha("LineLoad", self.LineLoads, a, b)
    def linedispl(self, a, b): return self._linha("LineDisplacement", self.LineDisplacements, a, b)
    def waterlevel(self, *p): return self._novo("UserWaterLevel", pts=p)
    def setglobalwaterlevel(self, wl, fase): self.niveis[fase.Name] = wl.pts
    def setmaterial(self, o, fase, mat): self.troca.append((o.Name, fase.Name, mat.Identification))
    def mesh(self, f): return "ok"

    def phase(self, prev):
        self.Phases.append(Phase(f"Phase_{len(self.Phases)}"))
        return self.Phases[-1]

    def activate(self, o, fase): self.ativos.setdefault(fase.Name, []).append(o.Name)

    def calculate(self):
        for p in self.Phases:
            trava = p.Name == TRAVA and getattr(p.Deform, "ArcLengthControl", "On") == "On"
            p.CalculationResult, p.LogInfo = ("2", "103") if trava else ("1", "0")
        assert self.Phases[-1].DeformCalcType == "Safety"
        self.Phases[-1].Reached.SumMsf = 1.55

    def save(self, arq): Path(arq).write_text("falso")
    def view(self, f): return 10001


_G = Input()


class Server:
    def new(self): _G.reset()


class RT:
    def __init__(self, nome=""): self.nome = nome

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return RT(f"{self.nome}.{k}" if self.nome else k)


class Output:
    def __init__(self, g):
        self.g, self.ResultTypes, self.Plots = g, RT(), []
        self.Phases = [Obj(p.Name, Identification=f"{p.Identification} [{p.Name}]", Steps=[]) for p in g.Phases]
        self.Phases[-1].Steps = [Obj(f"Step_{i}", i=i, fase=self.Phases[-1].Name, Reached=Obj("R", SumMsf=1 + .55 * min(1, i / 10))) for i in range(1, 21)]
        self.Interfaces = [Obj(i.Name + "_1", a=i.a, b=i.b, mae=i.Name) for i in g.Interfaces]

    def getsingleresult(self, st, tipo, pt): return .001 * st.i

    def getresults(self, *a):
        *obj, fase, tipo, loc = a
        k = [p.Name for p in self.Phases].index(getattr(fase, "fase", fase.Name))
        if obj:
            o = obj[0]
            if not any(o.mae in self.g.ativos.get(p.Name, []) for p in self.Phases[:k + 1]):
                return "not active"
            L = ((o.b[0] - o.a[0]) ** 2 + (o.b[1] - o.a[1]) ** 2) ** .5
            tg = ((o.b[0] - o.a[0]) / L, (o.b[1] - o.a[1]) / L)
            n = max(4, int(L / .02))
            P = [(o.a[0] + (o.b[0] - o.a[0]) * i / n, o.a[1] + (o.b[1] - o.a[1]) * i / n) for i in range(n + 1)]
            j = {"X": 0, "Y": 1}.get(tipo.nome.split(".")[1])
            if j is not None:
                return [p[j] for p in P]
            m = ["InterfaceTotalNormalStress", "InterfaceEffectiveNormalStress", "InterfaceShearStress"].index(tipo.nome.split(".")[1])
            return [CAMPO(k, *p, tg)[m] * (1 if m == 2 else -1) for p in P]
        # solo: grade; o muro anda como corpo rígido
        P = [(-10 + .1 * i, -9 + .1 * j) for i in range(301) for j in range(111)]
        u = {"X": lambda x, y: x, "Y": lambda x, y: y, "Ux": lambda x, y: -.001 * k + .0002 * k * -(y + 3),
             "Uy": lambda x, y: -.002 * k + .0002 * k * x, "Utot": lambda x, y: .002 * k, "dUtot": lambda x, y: .001}[tipo.nome.split(".")[1]]
        return [u(*p) for p in P]


def new_server(host="localhost", port=10000, password=None):
    assert password, "senha obrigatória"
    return (Server(), _G) if port == 10000 else (Server(), Output(_G))
