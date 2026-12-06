"""Nível 1 — Planta do galpão.

Lê o mapa desenhado no Tiled (mapa/galpao.tmj) e responde perguntas sobre ele.
Quem usa a planta só chama os métodos do contrato C1. Ninguém mais lê o arquivo do mapa,
então mudar o desenho no Tiled não exige mudar nenhum outro arquivo.

    planta = Planta()
    planta.zona_de(x, y)                    # área, piso e zonas de um ponto
    planta.livre(x, y, tipo)                # esse tipo de agente pode estar aqui?
    planta.prateleiras_entre(x1, y1, x2, y2)  # obstáculos na linha reta entre dois pontos
    planta.lugar(nome)                      # posição de um lugar com nome, ex. "doca_1"
    planta.lugares(prefixo)                 # nomes dos lugares que começam com o prefixo
    planta.ancoras(), planta.nos()          # equipamentos
    planta.caminho(origem, destino, tipo)   # rota desviando das prateleiras (A*)

Coordenadas sempre em metros, com (0, 0) no canto de cima à esquerda.
"""
import heapq
import json
import math
import os

_PASTA = os.path.dirname(os.path.abspath(__file__))

# Quanto "custa" andar em cada tipo de piso. Tipo ausente = proibido para esse agente.
# Custo maior = o agente evita, mas usa se precisar (ex.: pedestre atravessando corredor).
CUSTO = {
    "pedestre":     {"chao": 1.2, "passarela": 1.0, "cruzamento": 1.0, "corredor": 4.0, "doca": 3.0},
    "empilhadeira": {"chao": 1.5, "corredor": 1.0, "cruzamento": 1.2, "doca": 1.0},
}
OBSTACULOS = {"prateleira", "parede"}   # bloqueiam a visão e enfraquecem o sinal de rádio
_VIZ = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (-1, -1, math.sqrt(2))]


class Planta:
    def __init__(self, arquivo="mapa/galpao.tmj"):
        with open(os.path.join(_PASTA, arquivo), encoding="utf-8") as f:
            m = json.load(f)
        props = {p["name"]: p["value"] for p in m.get("properties", [])}
        self.cel = float(props.get("metros_por_celula", 0.5))   # tamanho de 1 célula (m)
        self.px_m = m["tilewidth"] / self.cel                    # pixels do Tiled por metro
        self.colunas, self.linhas = m["width"], m["height"]
        self.largura_m, self.altura_m = self.colunas * self.cel, self.linhas * self.cel

        tipo_do_gid = {}
        for ts in m["tilesets"]:
            for t in ts.get("tiles", []):
                p = {q["name"]: q["value"] for q in t.get("properties", [])}
                tipo_do_gid[ts["firstgid"] + t["id"]] = p.get("tipo", "chao")
        camadas = {c["name"]: c for c in m["layers"]}
        dados = camadas["piso"]["data"]
        # célula vazia no Tiled (gid 0) conta como parede; os bits altos do gid são espelhamento
        self.grade = [[tipo_do_gid.get(dados[l * self.colunas + c] & 0x1FFFFFFF, "parede")
                       for c in range(self.colunas)] for l in range(self.linhas)]

        def objetos(nome):
            for o in camadas.get(nome, {}).get("objects", []):
                p = {q["name"]: q["value"] for q in o.get("properties", [])}
                yield o["name"], o["x"] / self.px_m, o["y"] / self.px_m, \
                    o.get("width", 0) / self.px_m, o.get("height", 0) / self.px_m, p

        self.zonas = [dict(nome=n, x=x, y=y, w=w, h=h, **p) for n, x, y, w, h, p in objetos("zonas")]
        self._ancoras, self._nos = [], []
        for n, x, y, _, _, p in objetos("equipamentos"):
            if p.get("tipo") == "no":
                self._nos.append({"id": n, "area": p.get("area"), "x": x, "y": y})
            else:
                self._ancoras.append((n, x, y))
        self._lugares = {n: (x, y) for n, x, y, _, _, _ in objetos("lugares")}
        self.rotulos = {p["rotulo"]: (x, y) for n, x, y, _, _, p in objetos("lugares") if "rotulo" in p}

        # para cada tipo de agente: em quais células ele cabe (a empilhadeira precisa de folga)
        self._pode = {}
        for tipo, custos in CUSTO.items():
            folga = 1 if tipo == "empilhadeira" else 0
            self._pode[tipo] = [[self._cabe(l, c, custos, folga) for c in range(self.colunas)]
                                for l in range(self.linhas)]

    # ---------- contrato C1 ----------
    def zona_de(self, x, y):
        area, zonas = None, [self.piso(x, y)]
        for z in self.zonas:
            if z["x"] <= x < z["x"] + z["w"] and z["y"] <= y < z["y"] + z["h"]:
                if "area" in z:
                    area = z["area"]
                else:
                    zonas.append(z.get("tipo", z["nome"]))
        return {"area": area, "zonas": zonas}

    def livre(self, x, y, tipo):
        l, c = self._celula(x, y)
        return self._dentro(l, c) and self._pode[tipo][l][c]

    def prateleiras_entre(self, x1, y1, x2, y2):
        """Quantos obstáculos (prateleiras ou paredes) a linha reta atravessa."""
        n, dentro = 0, False
        passos = max(1, int(math.hypot(x2 - x1, y2 - y1) / (self.cel / 2)))
        for i in range(passos + 1):
            s = i / passos
            ob = self.piso(x1 + (x2 - x1) * s, y1 + (y2 - y1) * s) in OBSTACULOS
            if ob and not dentro:
                n += 1
            dentro = ob
        return n

    def lugar(self, nome):
        return self._lugares[nome]

    def lugares(self, prefixo=""):
        return sorted(n for n in self._lugares if n.startswith(prefixo))

    def ancoras(self):
        return list(self._ancoras)

    def nos(self):
        return [dict(n) for n in self._nos]

    def caminho(self, origem, destino, tipo, evitar=()):
        """Rota de origem até destino para esse tipo de agente: lista de pontos (x, y).
        Usa A* na grade e depois corta os zigue-zagues onde houver linha reta livre.
        evitar: obstáculos temporários [(x, y, raio), ...], como uma empilhadeira parada."""
        custos, pode = CUSTO[tipo], self._pode[tipo]
        if evitar:
            pode = [linha[:] for linha in pode]
            for ox, oy, r in evitar:
                l0, c0 = self._celula(ox, oy)
                n = int(r / self.cel) + 1
                for l in range(l0 - n, l0 + n + 1):
                    for c in range(c0 - n, c0 + n + 1):
                        cx, cy = self._centro(l, c)
                        if self._dentro(l, c) and math.hypot(cx - ox, cy - oy) <= r:
                            pode[l][c] = False
        ini = self._mais_perto_livre(*self._celula(*origem), tipo, pode)
        fim = self._mais_perto_livre(*self._celula(*destino), tipo, pode)
        h = lambda a: math.hypot(a[0] - fim[0], a[1] - fim[1])
        aberta, veio, g = [(h(ini), ini)], {ini: None}, {ini: 0.0}
        while aberta:
            _, atual = heapq.heappop(aberta)
            if atual == fim:
                break
            l, c = atual
            for dl, dc, d in _VIZ:
                nl, nc = l + dl, c + dc
                if not (self._dentro(nl, nc) and pode[nl][nc]):
                    continue
                if dl and dc and not (pode[l + dl][c] and pode[l][c + dc]):
                    continue                       # não corta quina de prateleira
                ng = g[atual] + d * custos[self.grade[nl][nc]]
                if ng < g.get((nl, nc), math.inf):
                    g[(nl, nc)], veio[(nl, nc)] = ng, atual
                    heapq.heappush(aberta, (ng + h((nl, nc)), (nl, nc)))
        if fim not in veio:
            return [origem]
        cels, p = [], fim
        while p is not None:
            cels.append(p)
            p = veio[p]
        cels.reverse()
        pts = self._suaviza([self._centro(*cl) for cl in cels], cels, tipo, pode)
        maximo = max(custos[self.grade[l][c]] for l, c in cels)
        # liga a posição exata de origem e destino à rota, se a linha reta até eles for livre
        if self._reta_ok(origem, pts[1] if len(pts) > 1 else pts[0], tipo, maximo, pode):
            pts[0] = origem
        else:
            pts.insert(0, origem)
        if self.livre(*destino, tipo) and self._reta_ok(pts[-2] if len(pts) > 1 else pts[-1], destino, tipo, maximo, pode):
            pts[-1] = destino
        return pts

    # ---------- uso interno e da tela ----------
    def piso(self, x, y):
        l, c = self._celula(x, y)
        return self.grade[l][c] if self._dentro(l, c) else "parede"

    def _celula(self, x, y):
        return int(y // self.cel), int(x // self.cel)

    def _centro(self, l, c):
        return ((c + 0.5) * self.cel, (l + 0.5) * self.cel)

    def _dentro(self, l, c):
        return 0 <= l < self.linhas and 0 <= c < self.colunas

    def _cabe(self, l, c, custos, folga):
        for dl in range(-folga, folga + 1):
            for dc in range(-folga, folga + 1):
                nl, nc = l + dl, c + dc
                if not self._dentro(nl, nc) or self.grade[nl][nc] not in custos:
                    return False
        return True

    def _mais_perto_livre(self, l, c, tipo, pode=None):
        pode = pode or self._pode[tipo]
        for r in range(0, max(self.linhas, self.colunas)):
            cand = [(l + dl, c + dc) for dl in range(-r, r + 1) for dc in range(-r, r + 1)
                    if max(abs(dl), abs(dc)) == r and self._dentro(l + dl, c + dc) and pode[l + dl][c + dc]]
            if cand:
                return min(cand, key=lambda p: math.hypot(p[0] - l, p[1] - c))
        return (l, c)

    def _reta_ok(self, a, b, tipo, custo_max, pode=None):
        custos, pode = CUSTO[tipo], pode or self._pode[tipo]
        passos = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (self.cel / 8)))
        for i in range(passos + 1):
            s = i / passos
            x, y = a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s
            l, c = self._celula(x, y)
            if not (self._dentro(l, c) and pode[l][c]) or custos[self.grade[l][c]] > custo_max + 1e-9:
                return False
        return True

    def _custo_reta(self, a, b, tipo, pode):
        """Custo de andar em linha reta de a até b, ou None se a reta passa por lugar proibido."""
        custos = CUSTO[tipo]
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        passos = max(1, int(dist / (self.cel / 8)))
        total = 0.0
        for i in range(passos + 1):
            s = i / passos
            l, c = self._celula(a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
            if not (self._dentro(l, c) and pode[l][c]):
                return None
            total += custos[self.grade[l][c]]
        return total / (passos + 1) * dist

    def _suaviza(self, pts, cels, tipo, pode=None):
        """Troca trechos em zigue-zague por uma linha reta, mas só quando a reta é livre e
        NÃO custa mais que o trecho original (o pedestre não troca a passarela por um atalho
        pelo meio do corredor das empilhadeiras)."""
        pode = pode or self._pode[tipo]
        custos = CUSTO[tipo]
        acum = [0.0]
        for k in range(1, len(pts)):
            d = math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1])
            cu = (custos[self.grade[cels[k - 1][0]][cels[k - 1][1]]] + custos[self.grade[cels[k][0]][cels[k][1]]]) / 2
            acum.append(acum[-1] + d * cu)
        saida, i = [pts[0]], 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1:
                c = self._custo_reta(pts[i], pts[j], tipo, pode)
                if c is not None and c <= acum[j] - acum[i] + 0.05:
                    break
                j -= 1
            saida.append(pts[j])
            i = j
        return saida
