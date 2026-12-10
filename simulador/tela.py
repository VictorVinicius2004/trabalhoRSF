"""Tela do simulador (pygame-ce): desenha a planta, os equipamentos e os agentes.

A tela só OBSERVA: lê a planta e os agentes, nunca muda nada neles.

Tamanho: tudo é desenhado na escala ESCALA (2 = o dobro do tamanho original). Se a janela não
couber no monitor, a escala diminui sozinha até caber. Ao gravar quadros, usa ESCALA como está.
"""
import math

import pygame

ESCALA = 2.0         # 1 = tamanho original (20 px por metro)
PX_M = 20            # pixels por metro, na escala 1
TOPO = 34            # faixa de cima com os nomes das áreas, na escala 1
LADO = 300           # painel da direita, na escala 1
MARGEM_MONITOR = (40, 80)   # px que sobram na largura e na altura (barra de tarefas, título)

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
COR["alerta"] = (216, 30, 20)
COR["sinal_bom"] = (0, 150, 70)
COR["sinal_fraco"] = (230, 150, 0)
COR["branco"] = (255, 255, 255)
# tipo de evento C5 -> texto curto no painel de eventos (6.4); a cor vem de MOTIVO quando existe
NOME_EVENTO = {"acesso": "acesso", "invasao": "invasão", "confinado_tempo": "tempo NR-33",
               "confinado_lotacao": "lotação", "sos": "SOS", "colisao": "colisão",
               "sem_sinal": "sem sinal", "sinal_voltou": "sinal voltou", "bateria_baixa": "bateria baixa"}
# motivo do alerta C4 -> (texto na tela, cor)
MOTIVO = {
    "colisao": ("colisão", COR["alerta"]), "invasao": ("invasão", COR["alerta"]),
    "sos": ("SOS", COR["alerta"]), "confinado_tempo": ("tempo no confinado", COR["confinado"]),
    "confinado_lotacao": ("lotação", COR["confinado"]), "sem_sinal": ("sem sinal", COR["mudo"]),
    "bateria_baixa": ("bateria baixa", COR["mudo"]),
}
ESPERAS = ("esperando pedestre", "fila", "esperando empilhadeira passar")


class Tela:
    def __init__(self, planta, titulo="Simulador do galpão", escala=ESCALA):
        pygame.init()
        self.p = planta
        self.k = self._cabe_no_monitor(planta, escala)
        self.px_m, self.topo, self.lado = PX_M * self.k, self.e(TOPO), self.e(LADO)
        self.lm, self.am = int(planta.largura_m * self.px_m), int(planta.altura_m * self.px_m)
        self.tela = pygame.display.set_mode((self.lm + self.lado, self.am + self.topo))
        pygame.display.set_caption(titulo)
        self.f_peq = pygame.font.Font(None, self.e(17))
        self.f_med = pygame.font.Font(None, self.e(21))
        self.f_gde = pygame.font.Font(None, self.e(26))
        self.mostrar_rotas = True
        self.selecionado = None            # id do agente escolhido com o mouse (tecla S: SOS)
        self.radio = None                  # o Radio da simulação (4.6); a tela só lê
        self.mostrar_radio = False         # tecla R: linhas tag -> nó e X nas perdas
        self.servidor = None               # 6.4: o Servidor da simulação; a tela só lê o resumo()
        self.mostrar_legenda = False       # tecla L: a legenda no lugar de nós e eventos
        self._resumo = (None, None)        # (t, resumo): uma consulta ao banco por passo, não por quadro
        self._fundo = self._desenha_planta()

    @staticmethod
    def _cabe_no_monitor(planta, escala):
        """Diminui a escala se a janela for maior que o monitor (nunca ao gravar sem janela)."""
        if pygame.display.get_driver() in ("dummy", "offscreen"):
            return escala
        info = pygame.display.Info()
        if info.current_w <= 0 or info.current_h <= 0:
            return escala
        largura = planta.largura_m * PX_M + LADO
        altura = planta.altura_m * PX_M + TOPO
        cabe = min((info.current_w - MARGEM_MONITOR[0]) / largura,
                   (info.current_h - MARGEM_MONITOR[1]) / altura)
        return max(1.0, min(escala, cabe))

    def e(self, v):
        """Tamanho em pixels de algo que mede v na escala 1."""
        return max(1, round(v * self.k))

    def px(self, x, y):
        return int(x * self.px_m), int(y * self.px_m) + self.topo

    def metros(self, px, py):
        """O contrário de px(): de um ponto da janela para metros no galpão."""
        return px / self.px_m, (py - self.topo) / self.px_m

    def escolhe(self, mundo, px, py, tipo="pedestre", raio_m=1.5):
        """Seleciona o agente desse tipo mais perto do clique (ou ninguém, se clicou longe)."""
        x, y = self.metros(px, py)
        perto = [(math.hypot(a.x - x, a.y - y), a.id) for a in mundo if a.tipo == tipo]
        d, id = min(perto, default=(math.inf, None))
        self.selecionado = id if d <= raio_m else None
        return self.selecionado

    # ---------- planta (desenhada uma vez só) ----------
    def _desenha_planta(self):
        e, topo = self.e, self.topo
        s = pygame.Surface(self.tela.get_size())
        s.fill(COR["fundo"])
        p, c = self.p, self.p.cel * self.px_m
        for l in range(p.linhas):
            for k in range(p.colunas):
                t = p.grade[l][k]
                r = pygame.Rect(round(k * c), round(l * c) + topo, math.ceil(c), math.ceil(c))
                s.fill(COR[t], r)
                if t == "prateleira":
                    s.fill(COR["palete"], r.inflate(-e(3), -e(3)))
                elif t == "cruzamento":
                    # na passarela as listras ficam em pé; no corredor, deitadas
                    vizinhos = [p.grade[l][kk] for kk in (k - 1, k + 1) if 0 <= kk < p.colunas]
                    em_pe = "passarela" in vizinhos or "corredor" not in vizinhos
                    if (k if em_pe else l) % 2 == 0:
                        s.fill(COR["faixa"], r)
                elif t == "doca":
                    pygame.draw.line(s, COR["tinta"], r.topleft, r.bottomright, e(1))
        # faixas amarelas na borda dos corredores das empilhadeiras
        for l in range(p.linhas):
            for k in range(p.colunas):
                if p.grade[l][k] != "corredor":
                    continue
                for dl, dk in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    nl, nk = l + dl, k + dk
                    if 0 <= nl < p.linhas and 0 <= nk < p.colunas and p.grade[nl][nk] not in ("corredor", "cruzamento"):
                        x0, y0 = k * c, l * c + topo
                        if dk:
                            x = x0 + (c - 1 if dk > 0 else 0)
                            pygame.draw.line(s, COR["faixa"], (x, y0), (x, y0 + c - 1), e(2))
                        else:
                            y = y0 + (c - 1 if dl > 0 else 0)
                            pygame.draw.line(s, COR["faixa"], (x0, y), (x0 + c - 1, y), e(2))
        # zonas especiais (translúcidas) e áreas
        camada = pygame.Surface(s.get_size(), pygame.SRCALPHA)
        for z in p.zonas:
            r = pygame.Rect(*self.px(z["x"], z["y"]), int(z["w"] * self.px_m), int(z["h"] * self.px_m))
            if "area" in z:
                txt = self.f_med.render(z["nome"], True, COR["tinta"])
                if txt.get_width() > r.width - e(12):       # não cabe: só "Área C"
                    txt = self.f_med.render(z["nome"].split(" · ")[0], True, COR["tinta"])
                s.blit(txt, (r.x + e(8), e(9)))
                if r.x > 0:
                    for y in range(topo, self.am + topo, e(12)):
                        pygame.draw.line(s, COR["tinta"], (r.x, y), (r.x, y + e(6)), e(2))
                continue
            cor = COR.get(z.get("tipo"), COR["mudo"])
            camada.fill((*cor, 40), r)
            pygame.draw.rect(camada, (*cor, 230), r, e(2))
            rotulo = {"restrita": "Zona restrita", "confinado": "Confinado (NR-33)"}.get(z.get("tipo"), z["nome"])
            camada.blit(self.f_peq.render(rotulo, True, cor), (r.x + e(5), r.bottom - e(16)))
        s.blit(camada, (0, 0))
        # lugares com nome, âncoras e nós
        for nome, (x, y) in p.rotulos.items():
            cx, cy = self.px(x, y)
            pygame.draw.circle(s, COR["tinta"], (cx, cy), e(2))
            s.blit(self.f_peq.render(nome, True, COR["tinta"]), (cx + e(5), cy - e(6)))
        for _, x, y in p.ancoras():
            cx, cy = self.px(x, y)
            d = e(5)
            pygame.draw.polygon(s, COR["ancora"], [(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)])
        for n in p.nos():
            cx, cy = self.px(n["x"], n["y"])
            pygame.draw.rect(s, COR["no"], (cx - e(6), cy - e(6), e(12), e(12)), border_radius=e(2))
            txt = self.f_peq.render(f"nó {n['area']}", True, COR["no"])
            lado = cx + e(8) if cx + e(8) + txt.get_width() < self.lm else cx - e(8) - txt.get_width()
            s.blit(txt, (lado, cy - e(6)))
        return s

    # ---------- a cada quadro ----------
    def desenha(self, mundo, t, velocidade, pausado):
        self._t = t                         # para o ícone de alerta piscar no tempo da simulação
        self._etiquetas = []                # desenhadas por último, por cima de tudo
        tela = self.tela
        tela.blit(self._fundo, (0, 0))
        if self.mostrar_rotas:
            for a in mundo:
                if a.rota:
                    pts = [self.px(a.x, a.y)] + [self.px(x, y) for x, y in a.rota]
                    cor = COR["empilhadeira"] if a.tipo == "empilhadeira" else COR[a.funcao]
                    pygame.draw.lines(tela, cor, False, pts, self.e(1))
        if self.radio is not None:
            self._radio(mundo, t)
        for a in mundo:
            if a.tipo == "empilhadeira":
                self._empilhadeira(a)
        for a in mundo:
            if a.tipo == "pedestre":
                self._pedestre(a)
        for etiqueta in self._etiquetas:
            self._etiqueta(*etiqueta)
        self._painel(mundo, t, velocidade, pausado)

    def _empilhadeira(self, a):
        e = self.e
        fx, fy = a.dx, a.dy                 # frente
        lx, ly = -fy, fx                    # lado
        def pt(f, l):
            return self.px(a.x + fx * f + lx * l, a.y + fy * f + ly * l)
        corpo = [pt(-1.0, -0.55), pt(0.4, -0.55), pt(0.4, 0.55), pt(-1.0, 0.55)]
        pygame.draw.polygon(self.tela, COR["empilhadeira"], corpo)
        pygame.draw.polygon(self.tela, COR["tinta"], corpo, e(2))
        pygame.draw.polygon(self.tela, COR["tinta"], [pt(-0.7, -0.35), pt(-0.1, -0.35), pt(-0.1, 0.35), pt(-0.7, 0.35)])
        for l in (-0.3, 0.3):               # garfos
            pygame.draw.line(self.tela, COR["tinta"], pt(0.4, l), pt(1.3, l), e(3))
        cx, cy = self.px(a.x, a.y)
        if getattr(a, "freando", False):    # 3.6: anel vermelho = freio de alerta ligado
            pygame.draw.circle(self.tela, COR["alerta"], (cx, cy), int(1.6 * self.px_m), e(3))
        elif a.estado in ESPERAS:
            pygame.draw.circle(self.tela, COR["espera"], (cx, cy), int(1.4 * self.px_m), e(2))
        self.tela.blit(self.f_peq.render(a.id, True, COR["tinta"]), (cx - e(18), cy - e(34)))
        if getattr(a, "sinal", None):
            nome, cor = MOTIVO.get(a.sinal, (a.sinal, COR["alerta"]))
            texto = f"freando · {nome}" if getattr(a, "freando", False) else nome
            self._etiquetas.append((texto, cor, cx, cy + int(1.6 * self.px_m) + e(10)))   # logo abaixo do anel

    def _pedestre(self, a):
        e = self.e
        cx, cy = self.px(a.x, a.y)
        if a.id == self.selecionado:        # anel tracejado em volta do escolhido com o mouse
            for k in range(0, 360, 30):
                ang = math.radians(k)
                p0 = (cx + e(16) * math.cos(ang), cy + e(16) * math.sin(ang))
                p1 = (cx + e(16) * math.cos(ang + 0.3), cy + e(16) * math.sin(ang + 0.3))
                pygame.draw.line(self.tela, COR["tinta"], p0, p1, e(2))
        sinal, sos = getattr(a, "sinal", None), getattr(a, "sos", False)
        if sinal:                           # anel fixo + triângulo piscando: buzzer/LED/vibração
            nome, cor = MOTIVO.get(sinal, (sinal, COR["alerta"]))
            pygame.draw.circle(self.tela, cor, (cx, cy), e(12), e(2))
            if int(getattr(self, "_t", 0) * 4) % 2 == 0:
                self._triangulo(cx, cy - e(34), cor)
        elif a.estado in ESPERAS:
            pygame.draw.circle(self.tela, COR["espera"], (cx, cy), e(12), e(2))
        pygame.draw.circle(self.tela, COR[a.funcao], (cx, cy), e(7))
        pygame.draw.circle(self.tela, COR["faixa"], (cx, cy), e(7), e(2))
        self.tela.blit(self.f_peq.render(a.id, True, COR["tinta"]), (cx - e(16), cy - e(22)))
        if sos:                             # selo fixo: o botão foi apertado
            self._etiquetas.append(("SOS", COR["alerta"], cx + e(32), cy))
        if sinal and not (sinal == "sos" and sos):
            self._etiquetas.append((nome, cor, cx, cy + e(18)))   # o motivo fica fixo, mesmo com o ícone apagado

    def _radio(self, mundo, t):
        """4.6: o rádio, que seria invisível. Linha de cada tag ao nó que ela usa (verde: sinal
        sobrando; amarelo: pouco; vermelho: no limite), X nas mensagens perdidas no último meio
        segundo e nó cinza quando o cabo até o servidor está cortado."""
        e, r = self.e, self.radio
        nos = {n["id"]: self.px(n["x"], n["y"]) for n in self.p.nos()}
        if self.mostrar_radio:
            for a in mundo:
                if a.id not in r.enlace:
                    continue
                no, _, margem = r.enlace[a.id]
                cor = COR["sinal_bom"] if margem >= 10 else COR["sinal_fraco"] if margem >= 3 else COR["alerta"]
                self._tracejada(cor, self.px(a.x, a.y), nos[no])   # tracejada: não confunde com rota
            for tp, x, y in r.perdidas:
                if t - tp < 0.5:
                    cx, cy, d = *self.px(x, y), e(5)
                    pygame.draw.line(self.tela, COR["alerta"], (cx - d, cy - d), (cx + d, cy + d), e(2))
                    pygame.draw.line(self.tela, COR["alerta"], (cx - d, cy + d), (cx + d, cy - d), e(2))
        for no in r.cortados:                  # sempre visível: é estado da rede, não enfeite
            cx, cy = nos[no]
            pygame.draw.rect(self.tela, COR["mudo"], (cx - e(6), cy - e(6), e(12), e(12)), border_radius=e(2))
            self._etiquetas.append(("sem servidor", COR["mudo"], cx, cy + e(16)))

    def _tracejada(self, cor, a, b, traco=5, vao=4):
        e = self.e
        (x0, y0), (x1, y1) = a, b
        d = math.hypot(x1 - x0, y1 - y0)
        if d < 1:
            return
        ux, uy, s = (x1 - x0) / d, (y1 - y0) / d, 0.0
        while s < d:
            f = min(s + e(traco), d)
            pygame.draw.line(self.tela, cor, (x0 + ux * s, y0 + uy * s), (x0 + ux * f, y0 + uy * f), e(1))
            s = f + e(vao)

    def _etiqueta(self, texto, cor, cx, cy):
        """Texto branco numa pílula colorida, centrada em (cx, cy), sem sair do mapa."""
        e = self.e
        txt = self.f_peq.render(texto, True, COR["branco"])
        w, h = txt.get_width() + e(10), txt.get_height() + e(2)
        cx = max(w // 2 + e(2), min(cx, self.lm - w // 2 - e(2)))
        caixa = (cx - w // 2, cy - h // 2, w, h)
        pygame.draw.rect(self.tela, cor, caixa, border_radius=h // 2)
        self.tela.blit(txt, (cx - txt.get_width() // 2, cy - txt.get_height() // 2 + e(1)))

    def _triangulo(self, cx, cy, cor, tam=10):
        """Triângulo de alerta com "!" centrado em (cx, cy)."""
        e = self.e
        d = e(tam)
        pygame.draw.polygon(self.tela, cor, [(cx, cy - d), (cx + d, cy + d * 0.8), (cx - d, cy + d * 0.8)])
        pygame.draw.line(self.tela, COR["branco"], (cx, cy - d * 0.35), (cx, cy + d * 0.25), e(2))
        pygame.draw.circle(self.tela, COR["branco"], (cx, int(cy + d * 0.55)), max(1, e(1)))

    @staticmethod
    def _situacao(a):
        """O que a lista do painel mostra ao lado de cada agente: o alerta, se houver."""
        sinal = getattr(a, "sinal", None)
        nome = MOTIVO.get(sinal, (sinal, None))[0]
        if getattr(a, "freando", False):
            verbo = "FREANDO" if a.tipo == "empilhadeira" else "PARANDO"
            return f"{verbo}: {nome}" if sinal else verbo, COR["alerta"]
        if sinal:
            return f"alerta: {nome}", MOTIVO.get(sinal, (None, COR["alerta"]))[1]
        if getattr(a, "sos", False):
            return "SOS apertado", COR["alerta"]
        cor = COR["espera"] if a.estado in ESPERAS else COR["mudo"]
        return a.estado.replace("indo para ", "indo p/ "), cor

    def _painel(self, mundo, t, velocidade, pausado):
        e, topo, lado = self.e, self.topo, self.lado
        x0, tela = self.lm + e(14), self.tela
        tela.fill(COR["fundo"], (self.lm, 0, lado, self.am + topo))
        pygame.draw.line(tela, COR["parede"], (self.lm, 0), (self.lm, self.am + topo), e(2))
        m, s = divmod(int(t), 60)
        tela.blit(self.f_gde.render(f"{m:02d}:{s:02d}   {velocidade:g}×{'   PAUSADO' if pausado else ''}",
                                    True, COR["tinta"]), (x0, e(9)))
        y = e(42)
        for a in mundo:
            cor = COR["empilhadeira"] if a.tipo == "empilhadeira" else COR[a.funcao]
            pygame.draw.circle(tela, cor, (x0 + e(5), y + e(6)), e(5))
            tela.blit(self.f_peq.render(f"{a.id}  {a.vel:3.1f} m/s", True, COR["tinta"]), (x0 + e(15), y))
            texto, cor_estado = self._situacao(a)
            tela.blit(self.f_peq.render(texto[:26], True, cor_estado), (x0 + e(112), y))
            y += e(19)
        y += e(10)
        pygame.draw.line(tela, COR["chao"], (x0, y - e(5)), (self.lm + lado - e(14), y - e(5)), e(1))
        if self.servidor is not None and not self.mostrar_legenda:
            self._painel_servidor(x0, y, t)
        else:
            self._legenda(x0, y)
        rodape = "L: legenda   R: rádio   D: derruba/religa servidor" if self.servidor is not None \
            else "R: rádio   D: derruba/religa servidor"
        tela.blit(self.f_peq.render(rodape, True, COR["mudo"]), (x0, self.am + topo - e(74)))
        tela.blit(self.f_peq.render("clique: escolhe pedestre   S: SOS", True, COR["mudo"]), (x0, self.am + topo - e(56)))
        tela.blit(self.f_peq.render("espaço: pausa   1 2 4 8: velocidade", True, COR["mudo"]), (x0, self.am + topo - e(38)))
        tela.blit(self.f_peq.render("C: mostra/esconde rotas   ESC: sai", True, COR["mudo"]), (x0, self.am + topo - e(20)))

    def resumo(self, t):
        """O resumo do servidor (6.3), consultado uma vez por passo da simulação."""
        if self._resumo[0] != t:
            self._resumo = (t, self.servidor.resumo(t))
        return self._resumo[1]

    def _painel_servidor(self, x0, y, t):
        """6.4: o que o servidor sabe. Uma linha por nó (ligado ou sem contato, e a fila offline)
        e os eventos gravados no banco, do mais novo para o mais velho. É aqui que quem assiste
        ao vídeo confere que o evento do mapa foi registrado."""
        e, tela = self.e, self.tela
        r = self.resumo(t)
        tela.blit(self.f_med.render("Nós", True, COR["tinta"]), (x0, y))
        y += e(20)
        for no, info in r["nos"].items():
            cor = COR["sinal_bom"] if info["ligado"] else COR["mudo"]
            pygame.draw.rect(tela, cor if info["ligado"] else COR["mudo"], (x0, y + e(2), e(10), e(10)),
                             border_radius=e(2))
            estado = "ligado" if info["ligado"] else "sem contato"
            # sem contato o servidor não sabe a fila: só a vê de novo quando o cabo volta
            fila = "fila ?" if not info["ligado"] else f"fila {info['fila']}" if info["fila"] else "fila vazia"
            tela.blit(self.f_peq.render(f"{no}   {estado}", True, cor), (x0 + e(16), y))
            tela.blit(self.f_peq.render(fila, True, COR["espera"] if info["fila"] and info["ligado"] else COR["mudo"]),
                      (x0 + e(170), y))
            y += e(18)
        y += e(8)
        tela.blit(self.f_med.render("Eventos no banco", True, COR["tinta"]), (x0, y))
        y += e(20)
        limite = self.am + self.topo - e(84)          # acima do rodapé
        eventos = list(reversed(r["eventos"]))
        if not eventos:
            tela.blit(self.f_peq.render("nenhum ainda", True, COR["mudo"]), (x0, y))
        for ev in eventos:
            if y + e(16) > limite:
                break
            m, s = divmod(int(ev["ts"]), 60)
            nome = NOME_EVENTO.get(ev["evento"], ev["evento"])
            if ev["evento"] == "acesso":
                nome = "entrou" if ev.get("detalhe") == "entrada" else "saiu"
            cor = MOTIVO.get(ev["evento"], (None, COR["tinta"]))[1]
            onde = ev.get("zona") or f"área {ev.get('area')}"
            tela.blit(self.f_peq.render(f"{m:02d}:{s:02d}", True, COR["mudo"]), (x0, y))
            tela.blit(self.f_peq.render(nome, True, cor), (x0 + e(40), y))
            tela.blit(self.f_peq.render(f"{', '.join(ev['ids'])} · {onde}"[:30], True, COR["tinta"]),
                      (x0 + e(130), y))
            y += e(17)

    def _legenda(self, x0, y):
        e, tela = self.e, self.tela
        itens = [("q", "corredor", "corredor"), ("q", "passarela", "passarela"),
                 ("q", "faixa", "cruzamento"), ("q", "doca", "doca"),
                 ("q", "palete", "prateleira"), ("c", "conferente", "conferente"),
                 ("c", "separador", "separador"), ("c", "manutencao", "manutenção"),
                 ("c", "empilhadeira", "empilhadeira"), ("a", "espera", "esperando"),
                 ("a", "alerta", "freando / alerta"), ("t", "alerta", "alerta pisca"),
                 ("s", "alerta", "botão SOS"), ("x", "alerta", "msg perdida (R)"),
                 ("l", "sinal_bom", "tag → nó (R)")]
        for i, (forma, chave, texto) in enumerate(itens):
            cx, cy = x0 + (i % 2) * e(136), y + (i // 2) * e(18)
            if forma == "q":
                tela.fill(COR[chave], (cx, cy + e(2), e(14), e(10)))
            elif forma == "c":
                pygame.draw.circle(tela, COR[chave], (cx + e(7), cy + e(7)), e(6))
            elif forma == "t":
                self._triangulo(cx + e(7), cy + e(7), COR[chave], tam=7)
            elif forma == "s":
                pygame.draw.rect(tela, COR[chave], (cx - e(2), cy + e(1), e(18), e(12)), border_radius=e(6))
            elif forma == "x":
                pygame.draw.line(tela, COR[chave], (cx + e(2), cy + e(2)), (cx + e(12), cy + e(12)), e(2))
                pygame.draw.line(tela, COR[chave], (cx + e(2), cy + e(12)), (cx + e(12), cy + e(2)), e(2))
            elif forma == "l":
                self._tracejada(COR[chave], (cx, cy + e(7)), (cx + e(16), cy + e(7)), traco=4, vao=3)
            else:
                pygame.draw.circle(tela, COR[chave], (cx + e(7), cy + e(7)), e(7), e(2))
            tela.blit(self.f_peq.render(texto, True, COR["tinta"]), (cx + e(20), cy))
