"""Nível 2 — Pessoas e empilhadeiras.

Cada pessoa e cada empilhadeira é um Agente com uma lista de TAREFAS: "vá até tal lugar e
trabalhe lá tantos segundos". O caminho até o lugar é a planta que calcula (planta.caminho),
então ninguém digita coordenadas. Só este nível conhece a posição REAL de cada um.

Contrato C2 (o que os outros níveis podem usar):
    agente.id, agente.tipo, agente.x, agente.y, agente.vel, agente.dx, agente.dy, agente.bateria
    agente.passo(dt)        -> só o sim.py chama
    agente.frear(ligado)    -> só os atuadores (nível 3) chamam
Extras para a tela: agente.estado, agente.rota, agente.funcao, agente.destino
Estado da tag, escrito só pelo nível 3: agente.sos (botão SOS apertado),
    agente.sinal (motivo do alerta que o buzzer/LED está mostrando, ou None), agente.freando
"""
import math
import random

ESPERAS = ("esperando pedestre", "fila", "esperando empilhadeira passar")
CORPO = {"frente": 1.3, "tras": 1.0, "lado": 0.55}   # empilhadeira, do centro (igual ao config.METRICAS)

# lugares de trabalho de cada função; "picking" = todos os lugares picking_01, picking_02...
FUNCOES = {
    "conferente": ["conferencia", "conf_doca", "escritorio"],
    "separador": ["picking", "conferencia"],
    "manutencao": ["maquina", "escritorio", "tanque", "vestiario"],
}


# Uma tarefa = (lugares possíveis, quanto tempo trabalhar lá, nome da atividade).
# O agente escolhe, entre os lugares possíveis, um que nenhum colega esteja usando.
def tarefas_empilhadeira(planta, rnd, cfg):
    """Ciclo de trabalho: buscar palete numa doca, guardar no estoque, repetir."""
    while True:
        yield planta.lugares("doca"), rnd.uniform(*cfg["pausa_s"]), "carregando"
        yield planta.lugares("estoque"), rnd.uniform(*cfg["pausa_s"]), "guardando"


def tarefas_pedestre(planta, rnd, cfg, funcao):
    postos = []
    for p in FUNCOES[funcao]:
        postos += planta.lugares(p)            # "conf_doca" -> conf_doca_1, conf_doca_2...
    while True:
        yield postos, rnd.uniform(*cfg["pausa_s"]), "trabalhando"


def tarefas_roteiro(tarefas, espera_padrao):
    """Tarefas fixas de um roteiro, na ordem. Cada uma é um lugar ("estoque_06"), um ponto em
    metros ([30.0, 12.0], sempre em lista) ou um par (lugar ou ponto, segundos de trabalho lá).
    Acabada a lista, o agente para onde está."""
    for t in tarefas:
        lugar, espera = t if isinstance(t, tuple) else (t, espera_padrao)
        if isinstance(lugar, list):
            lugar = tuple(lugar)                 # ponto: (x, y)
        yield [lugar], espera, "trabalhando"


class Agente:
    def __init__(self, id, tipo, planta, mundo, x, y, cfg, atentos, tarefas, rnd, funcao=None,
                 exato=False, parte_em_s=None):
        """exato: vai ao ponto exato do lugar (sem espalhar em volta), como nos roteiros.
        parte_em_s: hora da primeira partida; sem ela, cada um começa num momento sorteado."""
        self.id, self.tipo, self.funcao = id, tipo, funcao
        self.x, self.y = x, y                  # posição REAL (só o simulador sabe)
        self.vel, self.dx, self.dy = 0.0, 1.0, 0.0
        self.bateria = rnd.uniform(70, 100)    # % da tag; quem gasta é o nível 3, a cada envio
        self.estado, self.rota, self.destino = "parado", [], None
        self.sos = False                       # o nível 3 liga quando o botão SOS é apertado
        self.sinal = None                      # o nível 3 põe o motivo do alerta (buzzer, LED, vibração)
        self._planta, self._mundo, self._cfg, self._atentos = planta, mundo, cfg, atentos
        self._tarefas, self._rnd = tarefas, rnd
        var = cfg.get("variacao", 0)
        self._vmax = cfg["vel_max"] * rnd.uniform(1 - var, 1 + var)
        self._pausa = rnd.uniform(0, 3)        # começam em momentos diferentes
        if parte_em_s is not None:
            self._pausa = parte_em_s
        self._exato = exato
        self._atividade = "parado"
        self._indo = "parado"
        self._duracao = 0.0
        self._recalcula = 0.0
        self._contorno = 0.0                   # tempo até poder recalcular a volta numa empilhadeira
        self._freando = False
        self._esperando = 0.0                  # há quanto tempo está parado esperando alguém
        self._cede, self._volta, self._cedendo = None, None, 0.0   # dando passagem a outra empilhadeira
        self._giro = None                      # empilhadeira que impede o giro na curva
        self._re = False                       # dando ré (anda sem virar)

    # ---------- contrato C2 ----------
    def frear(self, ligado):
        self._freando = ligado

    @property
    def freando(self):
        """Freio de alerta ligado (a tela desenha o anel vermelho)."""
        return self._freando

    def passo(self, dt):
        if self._pausa > 0:                    # trabalhando num posto
            self._pausa -= dt
            if self._pausa <= 0:
                self._proxima_tarefa()
            return
        if self._cede is not None:             # encostado, esperando a outra empilhadeira passar
            self._cedendo += dt
            o = self._cede
            if (not self.rota and math.hypot(o.x - self.x, o.y - self.y) > 4.0) or self._cedendo > 15.0:
                self.rota = self._planta.caminho((self.x, self.y), self._volta, self.tipo)[1:]
                self._cede, self._re, self.estado = None, False, self._indo
                if self.rota:
                    self._vira_para(self.rota[0])
        if not self.rota:
            if self._cede is None:
                self._proxima_tarefa()
            return
        alvo = self._vel_alvo(dt)
        c = self._cfg
        if alvo > self.vel:
            self.vel = min(alvo, self.vel + c["acel"] * dt)
        else:
            forte = self._freando or alvo == 0
            self.vel = max(alvo, self.vel - (c["freio"] if forte else c["desac"]) * dt)
        self._anda(self.vel * dt)
        if self.tipo == "pedestre":
            self._desvia(dt)
            if self._atentos:
                self._fora_do_corpo(dt)

    # ---------- comportamento ----------
    def _desvia(self, dt):
        """Pedestre dá um passo pro lado para não atravessar uma empilhadeira. Se a rota
        passa por uma empilhadeira parada, recalcula a rota contornando ela."""
        perto = [o for o in self._mundo if o.tipo == "empilhadeira"
                 and 1e-6 < math.hypot(self.x - o.x, self.y - o.y) < 1.2]
        if not perto:
            return
        for o in perto:
            rx, ry = self.x - o.x, self.y - o.y
            d = math.hypot(rx, ry)
            passo = min(0.8 * dt, 1.2 - d)
            nx, ny = self.x + rx / d * passo, self.y + ry / d * passo
            if self._planta.livre(nx, ny, self.tipo):
                self.x, self.y = nx, ny
        if not self.rota:
            return
        fx, fy = self.rota[-1]
        if math.hypot(fx - self.x, fy - self.y) < 1.5:   # destino ocupado: trabalha ao lado
            self.rota, self.vel = [], 0.0
            self._pausa, self.estado = self._duracao, self._atividade
            return
        self._recalcula -= dt
        if self._recalcula <= 0:
            self._recalcula = 1.0                         # no máximo 1 vez por segundo
            evitar = [(o.x, o.y, 1.4) for o in perto if o.vel < 0.3]
            if evitar or not self._linha_livre(self.rota[0]):
                self.rota = self._planta.caminho((self.x, self.y), (fx, fy), self.tipo, evitar)[1:]

    def _fora_do_corpo(self, dt):
        """Pessoa atenta não entra no corpo de uma empilhadeira (garfo, lateral, traseira):
        se encostou, sai para fora pelo lado mais perto e, se ela está parada, recalcula a
        rota em volta do corpo (no máximo 1 vez por segundo)."""
        self._contorno -= dt
        for o in self._mundo:
            if o.tipo != "empilhadeira" or math.hypot(o.x - self.x, o.y - self.y) > 2.5:
                continue
            d = _dist_corpo(o, self.x, self.y)
            if d >= 0.45:
                continue
            # direção para fora: do ponto do corpo mais perto até a pessoa
            rx, ry = self.x - o.x, self.y - o.y
            f, l = rx * o.dx + ry * o.dy, -rx * o.dy + ry * o.dx
            fc = max(-CORPO["tras"], min(CORPO["frente"], f))
            lc = max(-CORPO["lado"], min(CORPO["lado"], l))
            if d < 1e-6:                                   # dentro: sai pela borda mais perto
                fc, lc = (f, math.copysign(CORPO["lado"], l or 1.0))
            px, py = o.x + o.dx * fc - o.dy * lc, o.y + o.dy * fc + o.dx * lc
            vx, vy = self.x - px, self.y - py
            n = math.hypot(vx, vy) or 1.0
            passo = min(1.5 * dt, 0.45 - d)
            nx, ny = self.x + vx / n * passo, self.y + vy / n * passo
            if self._planta.livre(nx, ny, self.tipo):
                self.x, self.y = nx, ny
            if o.vel < 0.3 and self.rota and self._contorno <= 0:
                self._contorno = 1.0
                fx, fy = self.rota[-1]
                if _dist_corpo(o, fx, fy) < 1.0:                  # posto ocupado: trabalha ao lado
                    self.rota, self.vel = [], 0.0
                    self._pausa, self.estado = self._duracao, self._atividade
                    return
                paradas = [(e.x + e.dx * 0.15, e.y + e.dy * 0.15, 1.7) for e in self._mundo   # meio do corpo
                           if e.tipo == "empilhadeira" and e.vel < 0.3
                           and math.hypot(e.x - self.x, e.y - self.y) < 5.0]
                nova = self._planta.caminho((self.x, self.y), (fx, fy), self.tipo, paradas)[1:]
                if nova:
                    self.rota = nova
                else:
                    self._sai_da_frente(o)

    def _sai_da_frente(self, e):
        """Sem como contornar a empilhadeira e: anda para o lado, para fora da linha dela, e de
        lá segue a rota (ela passa enquanto isso)."""
        rx, ry = self.x - e.x, self.y - e.y
        l = -rx * e.dy + ry * e.dx                          # de que lado da linha dela estou
        for lado in (math.copysign(1.0, l or 1.0), -math.copysign(1.0, l or 1.0)):
            andar = CORPO["lado"] + 1.0 - lado * l            # até ficar a 1,55 m da linha dela
            px, py = self.x - e.dy * lado * andar, self.y + e.dx * lado * andar
            if self._planta.livre(px, py, self.tipo) and self._linha_livre((px, py)):
                self.rota = [(px, py)] + self.rota
                return

    def _linha_livre(self, alvo):
        tx, ty = alvo
        n = max(1, int(math.hypot(tx - self.x, ty - self.y) / 0.1))
        return all(self._planta.livre(self.x + (tx - self.x) * i / n, self.y + (ty - self.y) * i / n, self.tipo)
                   for i in range(n + 1))

    def _proxima_tarefa(self):
        try:
            possiveis, duracao, atividade = next(self._tarefas)
        except StopIteration:                  # roteiro acabou: fica parado onde está
            self.rota, self.vel = [], 0.0
            self._pausa, self.estado = math.inf, "fim do roteiro"
            return
        ocupados = {o.destino for o in self._mundo if o is not self and o.tipo == self.tipo}
        livres = [p for p in possiveis if p not in ocupados and p != self.destino] or possiveis
        destino = self._rnd.choice(livres)
        self.destino = destino
        lx, ly = destino if isinstance(destino, tuple) else self._planta.lugar(destino)
        for _ in range(0 if self._exato else 10):   # não param todos exatamente no mesmo ponto
            px, py = lx + self._rnd.uniform(-0.6, 0.6), ly + self._rnd.uniform(-0.6, 0.6)
            if self._planta.livre(px, py, self.tipo):
                lx, ly = px, py
                break
        self.rota = self._planta.caminho((self.x, self.y), (lx, ly), self.tipo)[1:]
        self._duracao, self._atividade = duracao, atividade
        self._indo = f"indo para {destino}"
        self.estado = self._indo

    def _vel_alvo(self, dt):
        c, v = self._cfg, self._vmax
        if self._freando:
            return 0.0
        if self.tipo == "empilhadeira":        # devagar em cruzamento e na doca, olhando 2,5 m à frente
            for k in (0.0, 2.5):
                piso = self._planta.zona_de(self.x + self.dx * k, self.y + self.dy * k)["zonas"][0]
                if piso == "cruzamento":
                    v = min(v, c["vel_cruzamento"])
                elif piso == "doca":
                    v = min(v, c["vel_doca"])
        # curva: chega no próximo ponto numa velocidade que permite virar
        tx, ty = self.rota[0]
        d = math.hypot(tx - self.x, ty - self.y)
        if len(self.rota) == 1:
            v_ponto = 0.0
        else:
            ax, ay = tx - self.x, ty - self.y
            bx, by = self.rota[1][0] - tx, self.rota[1][1] - ty
            na, nb = math.hypot(ax, ay), math.hypot(bx, by)
            cosv = (ax * bx + ay * by) / (na * nb) if na > 1e-6 and nb > 1e-6 else 1.0
            ang = math.acos(max(-1.0, min(1.0, cosv)))
            v_ponto = max(c["vel_curva_min"], v * math.cos(ang / 2) ** 2)
        v = min(v, math.sqrt(v_ponto ** 2 + 2 * c["desac"] * d))
        if self._atentos:
            v = min(v, self._percebe(dt))
        return v

    def _ve(self, o):
        return self._planta.prateleiras_entre(self.x, self.y, o.x, o.y) == 0

    def _percebe(self, dt):
        """Reage só a quem dá pra VER: nada através de prateleiras. É por isso que os
        cruzamentos cegos são perigosos, e é ali que o sistema de alerta faz diferença."""
        limite, motivo, bloqueio = math.inf, "", None
        if self.tipo == "pedestre":
            # na passarela o pedestre se sente seguro; fora dela, presta atenção nas máquinas
            aqui = self._planta.zona_de(self.x, self.y)["zonas"][0]
            frente = self._planta.zona_de(self.x + self.dx * 1.5, self.y + self.dy * 1.5)["zonas"][0]
            no_corredor = not (aqui == "passarela" and frente == "passarela")
        for o in self._mundo:
            if o is self:
                continue
            rx, ry = o.x - self.x, o.y - self.y
            dist = math.hypot(rx, ry)
            if dist > self._cfg["ve_ate_m"] or dist < 1e-6:
                continue
            if self.tipo == "empilhadeira":
                frente = rx * self.dx + ry * self.dy          # quanto o outro está à minha frente
                lado = abs(rx * self.dy - ry * self.dx)       # quanto está fora da minha linha
                if o.tipo == "empilhadeira":
                    # outra empilhadeira no meu caminho: freia a tempo de não encostar nela
                    folga = 0.0 if o is self._giro else self._folga_empilhadeira(o)
                    if folga is not None and (folga < 0.5 or self._ve(o)):
                        # a outra pode vir na minha direção: cada uma conta com metade da folga
                        lim = 0.0 if folga <= 0 else math.sqrt(self._cfg["desac"] * folga)
                        if lim < min(limite, self._vmax):
                            limite, motivo, bloqueio = lim, "fila", o
                    continue
                # pedestre no meu caminho (na direção atual ou na da próxima curva)
                frentes = [rx * dx + ry * dy for dx, dy in self._direcoes()
                           if abs(rx * dy - ry * dx) < CORPO["lado"] + 0.6]
                frentes = [f for f in frentes if f > 0]
                if o is self._giro:
                    frentes = [0.0]                          # está onde eu ia virar
                if not frentes or not self._ve(o):
                    continue
                lim, m = (0.0 if min(frentes) < 3 else 1.0), "esperando pedestre"
            else:
                if not no_corredor or o.tipo != "empilhadeira" or o.vel < 0.3:
                    continue
                vem = -(rx * o.dx + ry * o.dy)                # estou na frente da empilhadeira?
                lado = abs(rx * o.dy - ry * o.dx)             # quão longe da linha dela
                if vem <= 0 or lado > 2.5 or not self._ve(o):
                    continue
                lim, m = 0.0, "esperando empilhadeira passar"
            if lim < limite:
                limite, motivo, bloqueio = lim, m, o
        if limite == 0.0 and self.vel < 0.05:
            self._esperando += dt
            # impasse entre empilhadeiras: a de número maior encosta e dá passagem
            # (se ela não achar onde encostar, depois de 8 s a outra tenta)
            if (self.tipo == "empilhadeira" and bloqueio is not None and bloqueio.tipo == "empilhadeira"
                    and self._cede is None
                    and (self._esperando > 3.0 and bloqueio.id < self.id or self._esperando > 8.0)):
                self._esperando = 0.0
                self._dar_passagem(bloqueio)
            # pedestre parado no caminho há mais de 6 s: recalcula a rota em volta dele
            elif (self.tipo == "empilhadeira" and bloqueio is not None and bloqueio.tipo == "pedestre"
                    and self._esperando > 6.0):
                self._esperando = 0.0
                nova = self._planta.caminho((self.x, self.y), self.rota[-1], self.tipo,
                                            [(bloqueio.x, bloqueio.y, 1.8)])[1:]
                if nova:
                    self.rota = nova
                    self._vira_para(nova[0])
        else:
            self._esperando = 0.0
        if motivo:
            self.estado = motivo
        elif self.estado in ESPERAS:
            self.estado = self._indo
        return limite

    def _direcoes(self):
        """A direção em que ando e, perto de uma curva (a menos de 3 m), a de depois dela."""
        direcoes = [(self.dx, self.dy)]
        if len(self.rota) > 1 and math.hypot(self.rota[0][0] - self.x, self.rota[0][1] - self.y) < 3.0:
            bx, by = self.rota[1][0] - self.rota[0][0], self.rota[1][1] - self.rota[0][1]
            n = math.hypot(bx, by)
            if n > 1e-6:
                direcoes.append((bx / n, by / n))
        return direcoes

    def _folga_empilhadeira(self, o):
        """Quanto ainda posso andar antes de encostar na empilhadeira o, ou None se ela não está
        no meu caminho. Olha a direção atual e a da próxima curva da rota. Os corpos são
        retângulos (CORPO), e o dela pode estar virado."""
        direcoes = self._direcoes()
        menor = None
        for dx, dy in direcoes:
            rx, ry = o.x - self.x, o.y - self.y
            frente, lado = rx * dx + ry * dy, abs(rx * dy - ry * dx)
            cos, sen = abs(o.dx * dx + o.dy * dy), abs(o.dx * dy - o.dy * dx)
            meio_comp, meia_larg = (CORPO["frente"] + CORPO["tras"]) / 2, CORPO["lado"]
            ext_lado = meio_comp * sen + meia_larg * cos        # quanto o corpo dela ocupa de lado
            ext_frente = meio_comp * cos + meia_larg * sen      # e na minha direção
            if frente > 0 and lado < CORPO["lado"] + ext_lado + 0.3:
                folga = frente - CORPO["frente"] - ext_frente - 0.4
                menor = folga if menor is None else min(menor, folga)
        if len(direcoes) > 1:
            # ao virar na curva o corpo gira no lugar: se ele virado encosta nela, para antes
            (px, py), (dx, dy) = self.rota[0], direcoes[1]
            if _corpos_encostam(px, py, dx, dy, o.x, o.y, o.dx, o.dy, 0.3):
                folga = math.hypot(px - self.x, py - self.y) - 1.0
                menor = folga if menor is None else min(menor, folga)
        return menor

    def _dar_passagem(self, o):
        """Vai para um ponto livre perto, fora do caminho da empilhadeira o, e espera lá."""
        caminho_dela = [(o.x, o.y)] + o.rota[:5]
        for r in (2.0, 3.0, 4.0, 5.0, 6.0):
            for k in range(16):
                px = self.x + r * math.cos(k * math.pi / 8)
                py = self.y + r * math.sin(k * math.pi / 8)
                if not self._planta.livre(px, py, self.tipo):
                    continue
                if _dist_linha(px, py, caminho_dela) < 2.2:
                    continue
                if any(math.hypot(px - a.x, py - a.y) < 3.0 for a in self._mundo
                       if a is not self and a.tipo == "empilhadeira"):
                    continue
                rota = self._planta.caminho((self.x, self.y), (px, py), self.tipo, [(o.x, o.y, 1.8)])
                if len(rota) > 1 and math.hypot(rota[-1][0] - px, rota[-1][1] - py) < 0.5:
                    self._cede, self._volta, self._cedendo = o, self.rota[-1], 0.0
                    self.rota, self.estado = rota[1:], "dando passagem"
                    self._vira_para(self.rota[0])
                    return
        # sem lugar para encostar: dá ré em linha reta, se houver espaço atrás
        for re in (2.0, 1.5, 1.0):
            px, py = self.x - self.dx * re, self.y - self.dy * re
            if (all(self._planta.livre(self.x - self.dx * k / 10, self.y - self.dy * k / 10, self.tipo)
                    for k in range(int(re * 10) + 1))
                    and not any(a is not self and a.tipo == "empilhadeira"
                                and _corpos_encostam(px, py, self.dx, self.dy, a.x, a.y, a.dx, a.dy, 0.1)
                                for a in self._mundo)):
                self._cede, self._volta, self._cedendo, self._re = o, self.rota[-1], 0.0, True
                self.rota, self.estado = [(px, py)], "dando ré"
                return

    def _vira_para(self, ponto):
        """Aponta para o ponto, para enxergar o caminho novo e não o antigo (se couber virado)."""
        d = math.hypot(ponto[0] - self.x, ponto[1] - self.y)
        if d < 1e-6:
            return
        ndx, ndy = (ponto[0] - self.x) / d, (ponto[1] - self.y) / d
        if self._quem_impede_giro(ndx, ndy) is None:
            self.dx, self.dy = ndx, ndy

    def _quem_impede_giro(self, ndx, ndy):
        """Quem o meu corpo encostaria se eu virasse no lugar para (ndx, ndy)."""
        for o in self._mundo:
            if o is self or math.hypot(o.x - self.x, o.y - self.y) > 4.0:
                continue
            if o.tipo == "empilhadeira":
                if _corpos_encostam(self.x, self.y, ndx, ndy, o.x, o.y, o.dx, o.dy, 0.1):
                    return o
            elif _dist_corpo(self, o.x, o.y, ndx, ndy) < 0.45:
                return o
        return None

    def _anda(self, dist):
        self._giro = None
        while dist > 1e-9 and self.rota:
            tx, ty = self.rota[0]
            d = math.hypot(tx - self.x, ty - self.y)
            if d < 1e-6:
                self.rota.pop(0)
                continue
            ndx, ndy = (tx - self.x) / d, (ty - self.y) / d
            if self._re:                       # de ré: anda para trás sem virar
                ndx, ndy = self.dx, self.dy
                andar = min(dist, d)
                self.x, self.y = self.x + (tx - self.x) / d * andar, self.y + (ty - self.y) / d * andar
                dist -= andar
                if andar == d:
                    self.rota.pop(0)
                continue
            if self.tipo == "empilhadeira" and ndx * self.dx + ndy * self.dy < 0.97:
                # vai girar no lugar: espera se o corpo virado encostar em outra empilhadeira
                o = self._quem_impede_giro(ndx, ndy)
                if o is not None:
                    self._giro, self.vel = o, 0.0
                    return
            self.dx, self.dy = ndx, ndy
            andar = min(dist, d)
            nx, ny = self.x + self.dx * andar, self.y + self.dy * andar
            if not self._planta.livre(nx, ny, self.tipo):
                # trava de segurança: nunca entra em prateleira ou parede; recalcula a rota
                self.rota = self._planta.caminho((self.x, self.y), self.rota[-1], self.tipo)[1:]
                return
            self.x, self.y = nx, ny
            dist -= andar
            if andar == d:
                self.rota.pop(0)
        if not self.rota and self._cede is not None:   # encostou: espera a outra passar
            self.vel = 0.0
        elif not self.rota:                    # chegou: trabalha no posto
            self.vel = 0.0
            self._pausa = self._duracao
            self.estado = self._atividade


def _corpos_encostam(ax, ay, adx, ady, bx, by, bdx, bdy, margem=0.0):
    """Os retângulos de duas empilhadeiras (posição e direção) se tocam? Teste dos eixos."""
    def cantos(x, y, dx, dy):
        f, t, l = CORPO["frente"] + margem, CORPO["tras"] + margem, CORPO["lado"] + margem
        return [(x + dx * a - dy * b, y + dy * a + dx * b) for a, b in ((f, l), (f, -l), (-t, -l), (-t, l))]
    pa, pb = cantos(ax, ay, adx, ady), cantos(bx, by, bdx, bdy)
    for ex, ey in ((adx, ady), (-ady, adx), (bdx, bdy), (-bdy, bdx)):
        ia = [x * ex + y * ey for x, y in pa]
        ib = [x * ex + y * ey for x, y in pb]
        if max(ia) <= min(ib) or max(ib) <= min(ia):
            return False
    return True


def _dist_corpo(e, px, py, dx=None, dy=None):
    """Distância do ponto (px, py) ao corpo (retângulo) da empilhadeira e, na direção dela
    ou na direção (dx, dy) se for dada (para saber como ela ficaria virada)."""
    dx, dy = (e.dx, e.dy) if dx is None else (dx, dy)
    rx, ry = px - e.x, py - e.y
    f, l = rx * dx + ry * dy, -rx * dy + ry * dx
    return math.hypot(max(-CORPO["tras"] - f, 0.0, f - CORPO["frente"]), max(abs(l) - CORPO["lado"], 0.0))


def _dist_linha(px, py, pontos):
    """Menor distância do ponto (px, py) à linha que passa pelos pontos, em ordem."""
    if len(pontos) == 1:
        return math.hypot(px - pontos[0][0], py - pontos[0][1])
    menor = math.inf
    for (ax, ay), (bx, by) in zip(pontos, pontos[1:]):
        vx, vy = bx - ax, by - ay
        s = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy or 1.0)))
        menor = min(menor, math.hypot(px - ax - s * vx, py - ay - s * vy))
    return menor


def criar_agentes(planta, cfg, semente):
    """Cria as empilhadeiras e os pedestres descritos em config.AGENTES."""
    rnd = random.Random(semente)
    mundo = []
    docas = planta.lugares("doca")
    for i in range(cfg["empilhadeiras"]):
        x, y = planta.lugar(docas[i % len(docas)])
        c = cfg["empilhadeira"]
        mundo.append(Agente(f"emp-{i+1:02d}", "empilhadeira", planta, mundo, x, y, c, cfg["atentos"],
                            tarefas_empilhadeira(planta, rnd, c), rnd))
    for i, funcao in enumerate(cfg["pedestres"]):
        c = cfg["pedestre"]
        tarefas = tarefas_pedestre(planta, rnd, c, funcao)
        x, y = planta.lugar(rnd.choice(planta.lugares(FUNCOES[funcao][-1])))
        mundo.append(Agente(f"ped-{i+1:02d}", "pedestre", planta, mundo, x, y, c, cfg["atentos"],
                            tarefas, rnd, funcao))
    return mundo


def criar_agentes_roteiro(planta, roteiro, cfg, semente):
    """Cria só os agentes de um roteiro (cenarios/), cada um com tarefas fixas.

    O movimento não depende da semente: sem variação de velocidade, sem partida sorteada e sem
    espalhar o destino. Assim a situação do teste é a mesma em todas as sementes, e só os níveis
    de cima (erro de medição, perda de pacote) mudam de uma execução para outra.

    Cada agente do roteiro:
        {"id": "emp-01", "tipo": "empilhadeira", "inicio": "doca_2", "tarefas": ["estoque_06"],
         "parte_em_s": 0.0, "atentos": False}
    Opcionais: "funcao" (pedestre; padrão "separador"), "parte_em_s" (padrão 0),
    "atentos" (padrão o de config.AGENTES), "vel_max" (padrão o do tipo em config.AGENTES),
    "espera_s" (tempo em cada tarefa sem tempo próprio; padrão 10),
    "bateria" (% inicial da tag; padrão sorteado entre 70 e 100).
    "inicio" e cada tarefa são nomes de lugar do mapa ou pontos em metros, sempre em lista
    ([2.0, 12.0]); uma tarefa também pode ser (lugar ou ponto, segundos).
    """
    rnd = random.Random(semente)
    mundo = []
    for a in roteiro["agentes"]:
        c = dict(cfg[a["tipo"]], variacao=0)
        if "vel_max" in a:
            c["vel_max"] = a["vel_max"]
        x, y = a["inicio"] if isinstance(a["inicio"], list) else planta.lugar(a["inicio"])
        funcao = a.get("funcao", "separador") if a["tipo"] == "pedestre" else None
        mundo.append(Agente(a["id"], a["tipo"], planta, mundo, x, y, c, a.get("atentos", cfg["atentos"]),
                            tarefas_roteiro(a["tarefas"], a.get("espera_s", 10.0)), rnd, funcao,
                            exato=True, parte_em_s=a.get("parte_em_s", 0.0)))
        if "bateria" in a:
            mundo[-1].bateria = float(a["bateria"])
    return mundo
