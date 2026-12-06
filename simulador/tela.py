"""Tela do simulador (pygame-ce): desenha a planta, os equipamentos e os agentes.

A tela só OBSERVA: lê a planta e os agentes, nunca muda nada neles.
"""
import math

import pygame

PX_M = 20            # pixels por metro
TOPO = 34            # faixa de cima com os nomes das áreas
LADO = 300           # painel da direita

COR = {
    "fundo": (246, 246, 243), "tinta": (21, 23, 26), "mudo": (95, 99, 106),
    "chao": (217, 214, 207), "corredor": (190, 185, 174), "passarela": (140, 196, 140),
    "cruzamento": (245, 245, 240), "parede": (58, 61, 66), "doca": (224, 184, 74),
    "prateleira": (107, 111, 120), "palete": (201, 164, 106), "faixa": (240, 196, 0),
    "restrita": (216, 30, 20), "confinado": (230, 120, 0), "ancora": (31, 95, 255),
    "no": (194, 24, 91), "empilhadeira": (255, 196, 0), "espera": (230, 120, 0),
    "conferente": (31, 95, 255), "separador": (0, 128, 128), "manutencao": (130, 60, 170),
}
NOME_FUNCAO = {"conferente": "conferente", "separador": "separador", "manutencao": "manutenção"}
ESPERAS = ("esperando pedestre", "fila", "esperando empilhadeira passar")


class Tela:
    def __init__(self, planta, titulo="Simulador do galpão"):
        pygame.init()
        self.p = planta
        self.lm, self.am = int(planta.largura_m * PX_M), int(planta.altura_m * PX_M)
        self.tela = pygame.display.set_mode((self.lm + LADO, self.am + TOPO))
        pygame.display.set_caption(titulo)
        self.f_peq = pygame.font.Font(None, 17)
        self.f_med = pygame.font.Font(None, 21)
        self.f_gde = pygame.font.Font(None, 26)
        self.mostrar_rotas = True
        self._fundo = self._desenha_planta()

    def px(self, x, y):
        return int(x * PX_M), int(y * PX_M) + TOPO

    # ---------- planta (desenhada uma vez só) ----------
    def _desenha_planta(self):
        s = pygame.Surface(self.tela.get_size())
        s.fill(COR["fundo"])
        p, c = self.p, self.p.cel * PX_M
        for l in range(p.linhas):
            for k in range(p.colunas):
                t = p.grade[l][k]
                r = pygame.Rect(round(k * c), round(l * c) + TOPO, math.ceil(c), math.ceil(c))
                s.fill(COR[t], r)
                if t == "prateleira":
                    s.fill(COR["palete"], r.inflate(-3, -3))
                elif t == "cruzamento":
                    # na passarela as listras ficam em pé; no corredor, deitadas
                    vizinhos = [p.grade[l][kk] for kk in (k - 1, k + 1) if 0 <= kk < p.colunas]
                    em_pe = "passarela" in vizinhos or "corredor" not in vizinhos
                    if (k if em_pe else l) % 2 == 0:
                        s.fill(COR["faixa"], r)
                elif t == "doca":
                    pygame.draw.line(s, COR["tinta"], r.topleft, r.bottomright, 1)
        # faixas amarelas na borda dos corredores das empilhadeiras
        for l in range(p.linhas):
            for k in range(p.colunas):
                if p.grade[l][k] != "corredor":
                    continue
                for dl, dk in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    nl, nk = l + dl, k + dk
                    if 0 <= nl < p.linhas and 0 <= nk < p.colunas and p.grade[nl][nk] not in ("corredor", "cruzamento"):
                        x0, y0 = k * c, l * c + TOPO
                        if dk:
                            x = x0 + (c - 1 if dk > 0 else 0)
                            pygame.draw.line(s, COR["faixa"], (x, y0), (x, y0 + c - 1), 2)
                        else:
                            y = y0 + (c - 1 if dl > 0 else 0)
                            pygame.draw.line(s, COR["faixa"], (x0, y), (x0 + c - 1, y), 2)
        # zonas especiais (translúcidas) e áreas
        camada = pygame.Surface(s.get_size(), pygame.SRCALPHA)
        for z in p.zonas:
            r = pygame.Rect(*self.px(z["x"], z["y"]), int(z["w"] * PX_M), int(z["h"] * PX_M))
            if "area" in z:
                txt = self.f_med.render(z["nome"], True, COR["tinta"])
                if txt.get_width() > r.width - 12:          # não cabe: só "Área C"
                    txt = self.f_med.render(z["nome"].split(" · ")[0], True, COR["tinta"])
                s.blit(txt, (r.x + 8, 9))
                if r.x > 0:
                    for y in range(TOPO, self.am + TOPO, 12):
                        pygame.draw.line(s, COR["tinta"], (r.x, y), (r.x, y + 6), 2)
                continue
            cor = COR.get(z.get("tipo"), COR["mudo"])
            camada.fill((*cor, 40), r)
            pygame.draw.rect(camada, (*cor, 230), r, 2)
            rotulo = {"restrita": "Zona restrita", "confinado": "Confinado (NR-33)"}.get(z.get("tipo"), z["nome"])
            camada.blit(self.f_peq.render(rotulo, True, cor), (r.x + 5, r.bottom - 16))
        s.blit(camada, (0, 0))
        # lugares com nome, âncoras e nós
        for nome, (x, y) in p.rotulos.items():
            cx, cy = self.px(x, y)
            pygame.draw.circle(s, COR["tinta"], (cx, cy), 2)
            s.blit(self.f_peq.render(nome, True, COR["tinta"]), (cx + 5, cy - 6))
        for _, x, y in p.ancoras():
            cx, cy = self.px(x, y)
            pygame.draw.polygon(s, COR["ancora"], [(cx, cy - 5), (cx + 5, cy), (cx, cy + 5), (cx - 5, cy)])
        for n in p.nos():
            cx, cy = self.px(n["x"], n["y"])
            pygame.draw.rect(s, COR["no"], (cx - 6, cy - 6, 12, 12), border_radius=2)
            txt = self.f_peq.render(f"nó {n['area']}", True, COR["no"])
            lado = cx + 8 if cx + 8 + txt.get_width() < self.lm else cx - 8 - txt.get_width()
            s.blit(txt, (lado, cy - 6))
        return s

    # ---------- a cada quadro ----------
    def desenha(self, mundo, t, velocidade, pausado):
        tela = self.tela
        tela.blit(self._fundo, (0, 0))
        if self.mostrar_rotas:
            for a in mundo:
                if a.rota:
                    pts = [self.px(a.x, a.y)] + [self.px(x, y) for x, y in a.rota]
                    cor = COR["empilhadeira"] if a.tipo == "empilhadeira" else COR[a.funcao]
                    pygame.draw.lines(tela, cor, False, pts, 1)
        for a in mundo:
            if a.tipo == "empilhadeira":
                self._empilhadeira(a)
        for a in mundo:
            if a.tipo == "pedestre":
                self._pedestre(a)
        self._painel(mundo, t, velocidade, pausado)

    def _empilhadeira(self, a):
        fx, fy = a.dx, a.dy                 # frente
        lx, ly = -fy, fx                    # lado
        def pt(f, l):
            return self.px(a.x + fx * f + lx * l, a.y + fy * f + ly * l)
        corpo = [pt(-1.0, -0.55), pt(0.4, -0.55), pt(0.4, 0.55), pt(-1.0, 0.55)]
        pygame.draw.polygon(self.tela, COR["empilhadeira"], corpo)
        pygame.draw.polygon(self.tela, COR["tinta"], corpo, 2)
        pygame.draw.polygon(self.tela, COR["tinta"], [pt(-0.7, -0.35), pt(-0.1, -0.35), pt(-0.1, 0.35), pt(-0.7, 0.35)])
        for l in (-0.3, 0.3):               # garfos
            pygame.draw.line(self.tela, COR["tinta"], pt(0.4, l), pt(1.3, l), 3)
        if a.estado in ESPERAS:
            pygame.draw.circle(self.tela, COR["espera"], self.px(a.x, a.y), int(1.4 * PX_M), 2)
        cx, cy = self.px(a.x, a.y)
        self.tela.blit(self.f_peq.render(a.id, True, COR["tinta"]), (cx - 18, cy - 34))

    def _pedestre(self, a):
        cx, cy = self.px(a.x, a.y)
        if a.estado in ESPERAS:
            pygame.draw.circle(self.tela, COR["espera"], (cx, cy), 12, 2)
        pygame.draw.circle(self.tela, COR[a.funcao], (cx, cy), 7)
        pygame.draw.circle(self.tela, COR["faixa"], (cx, cy), 7, 2)
        self.tela.blit(self.f_peq.render(a.id, True, COR["tinta"]), (cx - 16, cy - 22))

    def _painel(self, mundo, t, velocidade, pausado):
        x0, tela = self.lm + 14, self.tela
        tela.fill(COR["fundo"], (self.lm, 0, LADO, self.am + TOPO))
        pygame.draw.line(tela, COR["parede"], (self.lm, 0), (self.lm, self.am + TOPO), 2)
        m, s = divmod(int(t), 60)
        tela.blit(self.f_gde.render(f"{m:02d}:{s:02d}   {velocidade:g}×{'   PAUSADO' if pausado else ''}",
                                    True, COR["tinta"]), (x0, 9))
        y = 42
        for a in mundo:
            cor = COR["empilhadeira"] if a.tipo == "empilhadeira" else COR[a.funcao]
            pygame.draw.circle(tela, cor, (x0 + 5, y + 6), 5)
            tela.blit(self.f_peq.render(f"{a.id}  {a.vel:3.1f} m/s", True, COR["tinta"]), (x0 + 15, y))
            cor_estado = COR["espera"] if a.estado in ESPERAS else COR["mudo"]
            tela.blit(self.f_peq.render(a.estado.replace("indo para ", "indo p/ ")[:26], True, cor_estado), (x0 + 112, y))
            y += 19
        y += 10
        pygame.draw.line(tela, COR["chao"], (x0, y - 5), (self.lm + LADO - 14, y - 5), 1)
        itens = [("q", "corredor", "corredor"), ("q", "passarela", "passarela"),
                 ("q", "faixa", "cruzamento"), ("q", "doca", "doca"),
                 ("q", "palete", "prateleira"), ("c", "conferente", "conferente"),
                 ("c", "separador", "separador"), ("c", "manutencao", "manutenção"),
                 ("c", "empilhadeira", "empilhadeira"), ("a", "espera", "esperando")]
        for i, (forma, chave, texto) in enumerate(itens):
            cx, cy = x0 + (i % 2) * 136, y + (i // 2) * 18
            if forma == "q":
                tela.fill(COR[chave], (cx, cy + 2, 14, 10))
            elif forma == "c":
                pygame.draw.circle(tela, COR[chave], (cx + 7, cy + 7), 6)
            else:
                pygame.draw.circle(tela, COR[chave], (cx + 7, cy + 7), 7, 2)
            tela.blit(self.f_peq.render(texto, True, COR["tinta"]), (cx + 20, cy))
        tela.blit(self.f_peq.render("espaço: pausa   1 2 4 8: velocidade", True, COR["mudo"]), (x0, self.am + TOPO - 38))
        tela.blit(self.f_peq.render("C: mostra/esconde rotas   ESC: sai", True, COR["mudo"]), (x0, self.am + TOPO - 20))
