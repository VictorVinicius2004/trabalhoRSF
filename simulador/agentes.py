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
        self._freando = False
        self._esperando = 0.0                  # há quanto tempo está parado esperando alguém
        self._ignora = 0.0                     # tempo ignorando os outros (desfaz impasses)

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
        if not self.rota:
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
        if self._ignora > 0:
            self._ignora -= dt
            return math.inf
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
                if o.tipo == "empilhadeira" and frente > 0 and dist < 2.6:
                    lim, m = 0.0, "fila"           # colado em outra empilhadeira, mesmo na curva
                    if lim < limite:
                        limite, motivo, bloqueio = lim, m, o
                    continue
                if frente <= 0 or lado > 0.9 or not self._ve(o):
                    continue
                if o.tipo == "pedestre":
                    lim, m = (0.0 if frente < 3 else 1.0), "esperando pedestre"
                else:
                    lim, m = (0.0 if frente < 4 else math.inf), "fila"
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
            # impasse entre duas empilhadeiras de frente uma pra outra: segue por 3 s
            if (self._esperando > 5.0 and self.tipo == "empilhadeira" and bloqueio is not None
                    and bloqueio.tipo == "empilhadeira" and bloqueio._pausa <= 0):
                self._esperando, self._ignora = 0.0, 3.0
        else:
            self._esperando = 0.0
        if motivo:
            self.estado = motivo
        elif self.estado in ESPERAS:
            self.estado = self._indo
        return limite

    def _anda(self, dist):
        while dist > 1e-9 and self.rota:
            tx, ty = self.rota[0]
            d = math.hypot(tx - self.x, ty - self.y)
            if d < 1e-6:
                self.rota.pop(0)
                continue
            self.dx, self.dy = (tx - self.x) / d, (ty - self.y) / d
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
        if not self.rota:                      # chegou: trabalha no posto
            self.vel = 0.0
            self._pausa = self._duracao
            self.estado = self._atividade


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
