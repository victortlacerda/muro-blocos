"""Empuxo com terreno quebrado pelo método do GEO5 (só ângulos e forças; a escolha entre este e o da cunha está em calculo.py).

O paramento de cálculo sobe do canto do talão pelo plano inclinado da cunha de terra, com atrito φ', até o muro ou o terreno.
As pressões são a envoltória das de cada reta do terreno prolongada até esse paramento. Funções trazidas do app do muro de
gravidade, conferidas lá com relatórios do Gravity Wall e aqui com os de testes/conferir_geo5.py."""
from __future__ import annotations

import math

GAMMA_W = 10.0


def camada(cams, z):
    return next((c for c in cams if z < c["z_base"]), cams[-1])


def ka_coulomb(phi, delta, alfa, beta):
    raiz = math.sqrt(max(math.sin(phi + delta) * math.sin(phi - beta) / (math.cos(alfa + delta) * math.cos(alfa - beta)), 0))
    return math.cos(phi - alfa) ** 2 / (math.cos(alfa) ** 2 * math.cos(alfa + delta) * (1 + raiz) ** 2)


def kac_coulomb(phi, delta, alfa, beta, ka):
    if alfa >= math.pi / 4:
        return math.sqrt(ka)
    return math.cos(phi) * math.cos(beta) * (1 + math.tan(alfa) * math.tan(beta)) / (1 + math.sin(phi + delta + alfa - beta))


def angulo_cunha(phi, beta):
    """Ângulo ϑas do plano da cunha com a horizontal: ϑas = 90° + φ' − ϑa, com ϑa = φ' + ε (plano de ruptura ativo,
    fórmula do GEO5 com α = 0 e δ = β; terreno horizontal dá 45° + φ'/2). A coesão não entra: com c = 5 kPa o GEO5 manteve o
    ângulo do solo sem coesão. Terreno mais íngreme que φ' entra com β = φ', e o plano fica vertical."""
    beta = max(min(beta, phi), -0.9 * phi)               # em -φ' o plano ficaria a φ' e o Ka tenderia a infinito
    s = math.sin(phi - beta)
    M = math.sqrt(s * math.cos(beta) * math.sin(phi + beta) * math.cos(beta))
    return math.pi / 2 - math.atan2(math.cos(phi) * s * math.cos(beta), math.sin(phi) * s * math.cos(beta) + M)


class Atras:
    def __init__(self, c):
        self.c, self.cams = c, c["camadas"]
        self.terreno = c["terreno_pts"]
        t = self.terreno                           # pontos (x, z); o último trecho continua sem fim
        self.trechos, self.degraus = [], []        # degraus: paredes que descem, (x, z da borda, nº do trecho seguinte)
        ant = None                                 # None logo depois de um degrau: aí o trecho é outra reta
        for a, b in zip(t, t[1:]):
            if b[0] - a[0] > 1e-9:
                m = (a[1] - b[1]) / (b[0] - a[0])
                if self.trechos and ant is not None and abs(m - self.trechos[-1][2]) < 1e-6:
                    continue                       # ponto alinhado com o trecho anterior: é a mesma reta
                self.trechos.append((a[0], a[1], m))
                ant = m
            elif b[1] > a[1] + 1e-9:
                self.degraus.append((a[0], a[1], len(self.trechos)))
                ant = None
            elif b[1] < a[1] - 1e-9:               # parede que sobe: talude quase vertical
                self.trechos.append((a[0], a[1], 1e4))
                ant = None
        self.beta = math.atan(self.trechos[0][2])

    def z_terreno(self, x):
        k = max([i for i, t in enumerate(self.trechos) if t[0] <= x + 1e-12] or [0])
        x0, z0, m = self.trechos[k]
        return z0 - m * (x - x0)

    def trecho(self, x):
        return max([i for i, t in enumerate(self.trechos) if t[0] <= x + 1e-9] or [0])

    def z_degrau(self, x, phi, degrau):
        """Profundidade, no paramento em x, da reta a 45° + φ'/2 que sai da borda do degrau. Abaixo dela o empuxo é o do
        terreno de baixo (regra tirada dos resultados do GEO5)."""
        return degrau[1] + (degrau[0] - x) * math.tan(math.pi / 4 + phi / 2)

    def linhas(self, x, phi, z, inc=0.0):
        """Retas do terreno vistas por um paramento cujo topo está em x: [(z0, β, fator de Ka, 'max' | 'min')], com z0 a
        cota em que o prolongamento da reta corta o paramento. inc: dx/dz do paramento inclinado. Trecho mais íngreme que o anterior soma empuxo (envoltória
        pelo maior); menos íngreme limita (pelo menor). β > φ: reta a φ, com Ka·tan β/tan φ (ajuda do GEO5, "Distribution
        of Earth Pressures in case of Broken Terrain"). z: profundidade do ponto, que decide de que lado de cada degrau ele está."""
        out, ant = [], None
        z0r0 = self.z_terreno(x)
        ini, fim = self.trecho(x), len(self.trechos)
        for d in self.degraus:
            if d[2] <= ini:
                continue
            if z > self.z_degrau(x, phi, d):
                ini = d[2]
            else:
                fim = d[2]
                break
        for x0, z0, m in self.trechos[ini:fim]:
            b, f = math.atan(m), 1.0
            if b >= phi - 1e-9:
                f, b = math.tan(b) / math.tan(phi), phi - 1e-6
            b = max(b, -phi)                       # descida mais íngreme que φ: conta como φ (mais empuxo; evita Ka sem sentido)
            x0r, z0r = (x, self.z_terreno(x)) if x0 < x else (x0, z0)
            out.append(((z0r + math.tan(b) * (x0r - x + z0r0 * inc)) / (1 + math.tan(b) * inc), b, f, "ini" if ant is None else "max" if m > ant else "min"))
            ant = m
        return out

    def gama_ef(self, cm, z):
        return cm["gamma"] if z < self.c["h1"] - 1e-9 else cm["gamma_sat"] - GAMMA_W

    def sz(self, z, z0=0.0):
        """Tensão vertical efetiva do solo na profundidade z, sem q; z0 é a cota do terreno (negativa se acima do topo)."""
        s = self.cams[0]["gamma"] * max(0.0, min(0.0, z) - z0)
        a0 = max(z0, 0.0)
        for cm in self.cams:
            a, b = max(cm["z_topo"], a0), min(cm["z_base"], z)
            if b > a:
                seco = max(0.0, min(b, self.c["h1"]) - a)
                s += cm["gamma"] * seco + (cm["gamma_sat"] - GAMMA_W) * (b - a - seco)
        return s

    def quebras(self, z0, z1):
        zs = {z0, z1} | {cm["z_base"] for cm in self.cams if z0 < cm["z_base"] < z1} | {z for z in (0.0, self.c["h1"]) if z0 < z < z1}
        return sorted(zs)


def cunha(c, s, at, canto):
    """Plano da cunha de terra que sobe do canto (vértice do tardoz) até encontrar o tardoz ou o terreno. None se o
    lado do tardoz acima do canto é mais íngreme que o plano (não há cunha). O ângulo sai da fórmula do GEO5 com o β equivalente do
    terreno."""
    tz = s["tardoz"]
    (xa, za), (xb, zb) = tz[canto - 1], tz[canto]
    if xb - xa <= 1e-9 or zb <= at.z_terreno(xb) + 1e-9:      # sem saliência ou acima do terreno
        return None
    cm = camada(at.cams, zb - 1e-6)
    phi = math.radians(cm["phi"])
    th = min(angulo_cunha(phi, at.beta), angulo_cunha(phi, beta_equivalente(at, phi, xb, zb)))
    # o GEO5 decide se há cunha com o terreno junto ao muro (1 caso); o plano adotado também não pode entrar no muro
    if math.atan2(zb - za, xb - xa) >= th - 1e-9:
        return None
    x, zt = tz[canto]
    pts, z = [(x, zt)], zt
    for _ in range(200):
        cm = camada(at.cams, z - 1e-6)
        topo = cm["z_topo"] if cm is not at.cams[0] else -1e9
        b = beta_equivalente(at, math.radians(cm["phi"]), *tz[canto])
        th = angulo_cunha(math.radians(cm["phi"]), b)
        t = math.tan(th)
        cand = []                                     # (altura vencida, tipo); plano: x(h) = x − h/t, z(h) = z − h
        for (x0, z0), (x1, z1) in zip(tz[:canto], tz[1:canto + 1]):
            dx, dz = x1 - x0, z1 - z0
            den = dz / t - dx
            if abs(den) < 1e-12:
                continue
            h = ((x - x0) * dz - (z - z0) * dx) / den
            zi = z - h
            if h > 1e-7 and z1 < zt + 1e-9 and min(z0, z1) - 1e-9 <= zi <= max(z0, z1) + 1e-9 and min(x0, x1) - 1e-9 <= x - h / t <= max(x0, x1) + 1e-9:
                cand.append((h, "tardoz", (x0, z0)))
        for i, (x0, z0, m) in enumerate(at.trechos):
            fim = at.trechos[i + 1][0] if i + 1 < len(at.trechos) else 1e9
            h = (z - z0 + m * (x - x0)) / (1 + m / t)
            if h > 1e-9 and x0 - 1e-9 <= x - h / t <= fim + 1e-9:
                cand.append((h, "terreno", None))
        if topo > -1e8:
            cand.append((z - topo, "camada", None))
        if not cand:
            break
        h, fim, de = min(cand, key=lambda t: t[0])
        x, z = x - h / t, z - h
        if h > 1e-9:
            pts.append((x, z))
        if fim != "camada":
            return {"pts": pts, "fim": fim, "canto": canto, "lado": tz.index(de) if de else None}
    raise ArithmeticError("a cunha de terra não encontrou o muro nem o terreno")


def beta_equivalente(at, phi, x, z):
    """Inclinação única que representa o terreno quebrado no ângulo do plano da cunha que sai de (x, z): a da reta que vai do
    terreno junto ao muro até o ponto em que o raio a 45° + φ'/2, saindo de (x, z) para trás, encontra o terreno. Regra
    deduzida de relatórios do GEO5; com terreno reto é a própria inclinação."""
    x0, z0 = at.terreno[0]
    t = math.tan(math.pi / 4 + phi / 2)
    pts = [tuple(p) for p in at.terreno]
    m = at.trechos[-1][2]
    pts.append((max(pts[-1][0], x) + 1e4, pts[-1][1] - m * (max(pts[-1][0], x) + 1e4 - pts[-1][0])))
    d = lambda p: p[1] - (z - t * (p[0] - x))              # > 0: o ponto está abaixo do raio  # noqa: E731
    for p, q in zip(pts, pts[1:]):
        if q[0] <= x:
            continue
        dp, dq = d(p), d(q)
        if dq >= 0:
            f = 0.0 if dp >= 0 else dp / (dp - dq)
            xe, ze = p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])
            return math.atan2(z0 - ze, xe - x0) if xe - x0 > 1e-9 else 0.0
    return math.atan(m)


def segmentos(c, s, at):
    """Paramento de cálculo, de cima para baixo: [(x0, z0, x1, z1, 'real' | 'cunha')], e as cunhas de terra."""
    tz, seg, cunhas = s["tardoz"], [], []
    i, fim = len(tz) - 1, tz[-1]                       # sobe o tardoz; fim: ponto de baixo do trecho atual
    while i > 0:
        cu = cunha(c, s, at, i) if fim == tz[i] else None
        if cu is None:
            seg.append((*tz[i - 1], *fim, "real"))
            i, fim = i - 1, tz[i - 1]
            continue
        cunhas.append(cu)
        seg += [(*b, *a, "cunha") for a, b in zip(cu["pts"], cu["pts"][1:])]
        if cu["fim"] == "terreno":
            break
        i, fim = cu["lado"] + 1, cu["pts"][-1]
        if math.dist(fim, tz[i - 1]) < 1e-9:
            i, fim = i - 1, tz[i - 1]
    return seg[::-1], cunhas


def poligono_cunha(s, cu, at):
    tz, (xf, zf) = s["tardoz"], cu["pts"][-1]
    volta = tz[:cu["canto"]] if cu["fim"] == "terreno" else tz[cu["lado"] + 1:cu["canto"]]     # tardoz entre a cunha e o canto
    topo = [(x, z) for x, z in at.terreno if cu["fim"] == "terreno" and 1e-9 < x < xf - 1e-9][::-1]
    pol = cu["pts"] + topo + volta
    return [p for i, p in enumerate(pol) if math.dist(p, pol[i - 1]) > 1e-9]


def pressoes(c, at, seg):
    """Pressões por trecho homogêneo. Cada item tem as tensões nos extremos e as resultantes (coordenadas do GEO5).
    Terreno quebrado: envoltória das pressões de cada reta do terreno (Atras.linhas)."""
    out = []
    xp = next((x0 for x0, z0, x1, z1, t in seg if t == "cunha" and abs(z0 - at.z_terreno(x0)) < 1e-6), 0.0)   # plano que sai no terreno
    for x0, z0, x1, z1, tipo in seg:
        if z1 - z0 < 1e-9:
            continue
        alfa = math.atan2(x1 - x0, z1 - z0)
        inc = (x1 - x0) / (z1 - z0) if tipo == "real" else 0.0      # no plano da cunha o GEO5 mede as retas na vertical do topo
        zq = set(at.quebras(z0, z1))
        for cm in at.cams:
            f = math.radians(cm["phi"])
            zd = [at.z_degrau(xp, f, d) for d in at.degraus]
            zq |= {z for z in zd if z0 + 1e-9 < z < z1 - 1e-9}
            for zz in [z0] + [z + 1e-6 for z in zd]:
                zq |= {L[0] for L in at.linhas(xp, f, zz, inc) if z0 + 1e-9 < L[0] < z1 - 1e-9}
        zq = sorted(zq)
        for a, b in zip(zq[:-1], zq[1:]):
            if b - a < 1e-9:
                continue
            cm = camada(at.cams, (a + b) / 2)
            phi = math.radians(cm["phi"])
            delta = phi if tipo == "cunha" else math.radians(cm["delta"])
            ret = []                                  # por reta do terreno: tensões vertical e horizontal nos extremos
            for zt0, beta, f, modo in at.linhas(xp, phi, (a + b) / 2, inc):
                if (a + b) / 2 < zt0:
                    ret.append((0.0, 0.0, (0.0, 0.0), (0.0, 0.0), zt0, beta, modo))
                    continue
                k1 = ka_coulomb(phi, delta, alfa, beta)
                ka, kac = k1 * f, kac_coulomb(phi, delta, alfa, beta, k1)
                sg = (at.sz(a + 1e-7, zt0), at.sz(b - 1e-7, zt0))
                ret.append((ka, kac, sg, tuple(ka * (v + c["q"]) - 2 * cm["c"] * kac for v in sg), zt0, beta, modo))
            ts = {0.0, 1.0}
            solo = [tuple(v - x[0] * c["q"] for v in x[3]) for x in ret]     # a reta que manda é escolhida só pelo solo, sem q
            for i, r1 in enumerate(ret):
                for j in range(i + 1, len(ret)):
                    d0, d1 = solo[i][0] - solo[j][0], solo[i][1] - solo[j][1]
                    if d0 * d1 < 0:
                        ts.add(d0 / (d0 - d1))
                if r1[3][0] * r1[3][1] < 0:
                    ts.add(-r1[3][0] / (r1[3][1] - r1[3][0]))
            ts = sorted(ts)
            for t0, t1 in zip(ts[:-1], ts[1:]):
                if t1 - t0 < 1e-9:
                    continue
                def em(rr, t, k=3):
                    return rr[k][0] + t * (rr[k][1] - rr[k][0])
                tm, im = (t0 + t1) / 2, 0
                for i in range(1, len(ret)):
                    if (ret[i][6] == "max") == (em(solo, tm, i) > em(solo, tm, im)):
                        im = i
                m = ret[im]
                za, zb = a + t0 * (b - a), a + t1 * (b - a)
                pa, pb = max(em(m, t0), 0.0), max(em(m, t1), 0.0)
                P = (pa + pb) / 2 * (zb - za)
                zc = za + (zb - za) * ((pa + 2 * pb) / (3 * (pa + pb)) if pa + pb > 1e-12 else 0.5)
                out.append({"tipo": tipo, "solo": cm["nome"], "z0": za, "z1": zb, "alfa": math.degrees(alfa),
                            "delta": math.degrees(delta), "beta": math.degrees(m[5]), "zt0": m[4], "Ka": m[0], "Kac": m[1],
                            "sz0": em(m, t0, 2), "sz1": em(m, t1, 2), "p0": pa, "p1": pb, "P": P,
                            "Fx": P * math.cos(alfa + delta), "Fz": P * math.sin(alfa + delta),
                            "x": x0 + (zc - z0) * (x1 - x0) / (z1 - z0), "z": zc, "Pq": m[0] * c["q"] * (zb - za) if P > 0 else 0.0,
                            "reta": (im, m[6], m[5], (x0, z0, cm["nome"]))})
    if at.trechos[at.trecho(xp)][2] > 0 and not at.degraus:
        ligar_bermas(out, c["q"], math.atan(at.trechos[at.trecho(xp)][2]))
    for t in out:
        del t["reta"]
    return out


def ligar_bermas(out, q, b0):
    """Talude, berma e um segundo talude mais suave, com o terreno já subindo no topo do muro (b0): do início da faixa em que
    manda a berma ao fim da faixa em que manda o segundo talude, a tensão do solo é uma linha reta, e a sobrecarga fica com o
    Ka desse talude. Não está na ajuda do GEO5; medido em 2 muros aqui e 3 no de gabião. Com os dois taludes iguais o GEO5
    segue a envoltória comum."""
    faixas = []
    for t in out:
        if faixas and faixas[-1][0]["reta"] == t["reta"]:
            faixas[-1].append(t)
        else:
            faixas.append([t])
    for f, g in zip(faixas, faixas[1:]):
        (i, modo, _, onde), (j, modo2, b, onde2) = f[0]["reta"], g[0]["reta"]
        if not (i > 0 and modo == "min" and j > i and modo2 == "max" and b < b0 - 1e-6 and onde == onde2):
            continue
        a, z2, kq = f[0]["z0"], g[-1]["z1"], g[0]["Ka"] * q
        pa, pb = max(f[0]["p0"] - f[0]["Ka"] * q, 0.0), max(g[-1]["p1"] - kq, 0.0)
        for t in f + g:
            z0, z1 = t["z0"], t["z1"]
            p0, p1 = (kq + pa + (pb - pa) * (z - a) / (z2 - a) for z in (z0, z1))
            P, ang = (p0 + p1) / 2 * (z1 - z0), math.radians(t["alfa"] + t["delta"])
            z = z0 + (z1 - z0) * (p0 + 2 * p1) / (3 * (p0 + p1))
            t.update(p0=p0, p1=p1, P=P, Fx=P * math.cos(ang), Fz=P * math.sin(ang), Pq=kq * (z1 - z0),
                     x=t["x"] + (z - t["z"]) * math.tan(math.radians(t["alfa"])), z=z)


def talao(c, terreno):
    """Empuxo no fundo da sapata. Devolve E (horizontal, efetivo) e o momento dele no fundo, a componente vertical Fv e o
    momento dela em relação à extremidade do talão, ambos já sem o peso das colunas de terra sobre o talão (que calculo.py
    conta inteiras, sem a sobrecarga), o diagrama horizontal e o ângulo do plano."""
    cams = [{**m, "z_topo": m["z1"], "z_base": m["z2"], "delta": 0.0} for m in c["camadas"]]
    ter = [(x, -y) for x, y in terreno]
    if len(ter) == 1:
        ter.append((ter[0][0] + 100, ter[0][1]))
    k = {"camadas": cams, "terreno_pts": ter, "h1": c["zw"] if c["zw"] is not None else 1e6, "q": c["q"]}
    a = c["tb"] - c["t"]
    x0, tz = a + c["bt"], [(0.0, 0.0)]
    if c["n2"]:
        z = c["Hb"] - c["n2"] * c["h_bloco"]
        tz += [(0.0, z), (c["t2"] - c["t"], z)]
    tz += [(a, c["Hp"]), (x0, c["Hp"]), (x0, c["H"])]
    at = Atras(k)
    seg, cunhas = segmentos(k, {"tardoz": tz}, at)
    pr = pressoes(k, at, seg)
    E = sum(p["Fx"] for p in pr)
    ME = sum(p["Fx"] * (c["H"] - p["z"]) for p in pr)
    Fv, Mv = sum(p["Fz"] for p in pr), sum(p["Fz"] * (p["x"] - x0) for p in pr)

    # terra entre o plano e o talão (presa ao muro) menos as colunas inteiras, e a sobrecarga sobre ela
    plano = [(s[0], s[1], s[2], s[3]) for s in seg if s[4] == "cunha"]
    n, dx = 400, x0 / 400
    for i in range(n):
        x = (i + .5) * dx
        zt = at.z_terreno(x)
        fundo = c["Hp"] if x > a else c["Hb"] - c["n2"] * c["h_bloco"]
        zp = next((z0 + (z1 - z0) * (x - xa) / (xb - xa) for xa, z0, xb, z1 in plano if xa <= x <= xb and xb > xa), None)
        if zp is None:                          # à esquerda do ponto em que o plano sai no terreno: tudo fica preso ao muro
            continue
        w = (at.sz(min(max(zp, zt), fundo), zt) + c["q"]) * dx
        Fv, Mv = Fv - w, Mv - w * (x - x0)
    diag = sorted((p["z0"], p["p0"] * p["Fx"] / p["P"], p["z1"], p["p1"] * p["Fx"] / p["P"]) for p in pr if p["P"] > 1e-9)
    xa, z0, xb, z1 = plano[-1] if plano else (0, 0, 1, 0)
    return {"F": E, "M": ME, "Fv": Fv, "Mv": Mv, "diag": diag, "plano": math.degrees(math.atan2(z1 - z0, xb - xa)) if plano else None}
