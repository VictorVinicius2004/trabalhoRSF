"""Nível 4 — Rede sem fio (frente A).

Decide, para cada mensagem, se ela chega e para onde vai. Não simula ondas, só o efeito delas:
perda (e atraso). Usa a planta (C1) para distância, obstáculos no caminho, âncoras e nós.

O rádio nunca lê a posição real dos agentes: usa a posição MEDIDA que vem nas próprias
mensagens C3 (a regra da posição isolada). O erro de 0,15 m não muda nada na perda.

Contrato com o sim.py:
    Radio(planta, cfg, rnd)        cfg = config.RADIO + "dt" (o passo da simulação)
    radio.entregar(msgs, t) -> as mensagens que chegaram neste passo, cada uma com "destino"

O que entra e para onde vai:
    telemetria C3 de uma tag ->  destino = nó da área (tag -> âncoras da área -> cabo -> nó)
                             ->  destino = cada empilhadeira (P2P, para o decisor de colisão 5.1)
                             ->  destino = a própria empilhadeira, sem rádio (a tag é dela)
    alerta C4                ->  destino = alerta["alvo"]
                                 origem = alvo: local, sem rádio (a empilhadeira freando a si mesma)
                                 origem = um nó: pelas âncoras até a tag
                                 origem = outra tag: P2P

Modelo de perda (log-distância), com d em metros e k = obstáculos no caminho:
    PL = PL0 + 10·n·log10(d) + k·A_prat        sinal = P_tx − PL
    chance de perder = 1 / (1 + exp((sinal − sensibilidade) / largura))

Atraso (4.2): cada cópia entregue chega atraso_base_ms + uma variação sorteada depois de
enviada, e leva o campo "chegada". Uma mensagem é entregue no passo em que chega: se chega antes
do próximo passo (chegada < t + dt), sai nesta chamada; senão, espera na fila. Assim um atraso de
10 ms não vira 100 ms só porque a simulação anda de 0,1 em 0,1 s.

Reenvio (4.3), como o QoS 1 do MQTT: alertas C4 e mensagens com "sos" que se perdem são
enviados de novo, até tentativas_max vezes no total, cada nova tentativa reenvio_ms depois da
anterior. Posição de rotina nunca é reenviada. A cópia entregue leva "tentativas".

Escolha do nó (4.4): a tag manda ao nó da área onde ACHA que está (posição medida). Só troca de
nó quando passa margem_handover_m além da fronteira da área atual; perto da divisa, o erro de
medição faria a tag ir e voltar a cada passo. Cada troca fica em radio.trocas.

Falhas forçadas (4.5), para os testes 4 e 5:
    radio.perda_extra   somada à perda do modelo em todo envio sem fio: 1 − (1 − p)(1 − extra)
    radio.cortar(alvo) / radio.religar(alvo)   cabo nó <-> servidor e nó <-> nó;
                        alvo = id de um nó ou "servidor" (todos). radio.ligado(no) diz se passa.
    O sem fio continua funcionando com o cabo cortado: os alertas são decididos no nó e na tag.

Feito:  4.1 perda por distância e obstáculos · 4.2 atraso · 4.3 reenvio de alertas e SOS
        4.4 escolha do nó e handover · 4.5 falhas forçadas
"""
import heapq
import itertools
import math

from planta import OBSTACULOS


class Radio:
    def __init__(self, planta, cfg, rnd):
        self._planta, self._cfg, self._rnd = planta, cfg, rnd
        self.nos = {n["id"]: n for n in planta.nos()}
        self._no_da_area = {n["area"]: n["id"] for n in planta.nos()}
        self._ancoras = {}                     # área -> [(id, x, y)]
        for id, x, y in planta.ancoras():
            self._ancoras.setdefault(planta.zona_de(x, y)["area"], []).append((id, x, y))
        self._pos = {}                         # id da tag -> última posição medida (x, y)
        self._tipo = {}                        # id da tag -> "pedestre" | "empilhadeira"
        self._obst = {}                        # cache de obstáculos entre duas células
        self.enlace = {}                       # id da tag -> (nó, âncora (x, y), margem em dB) (tela)
        self.perdidas = []                     # (t, x, y) de mensagens perdidas no último segundo (tela)
        self._area = {z["area"]: z for z in planta.zonas if "area" in z}   # retângulo de cada área
        self.no_de = {}                        # id da tag -> nó que ela está usando
        self.trocas = []                       # (t, id da tag, nó antigo, nó novo): cada handover
        self.perda_extra = cfg.get("perda_extra", 0.0)   # 4.5: o teste 5 varia de 0 a 0,5
        self.cortados = set()                  # 4.5: nós com o cabo cortado
        self._fila = []                        # (chegada, ordem, mensagem): a caminho
        self._ordem = itertools.count()        # desempata chegadas iguais na ordem de envio

    # ---------- contrato com o sim.py ----------
    def entregar(self, msgs, t):
        """Põe as mensagens novas a caminho e devolve as que chegam neste passo, em ordem de chegada."""
        for m in msgs:
            if m.get("tipo") == "alerta":
                self._alerta(m, t)
            else:
                self._telemetria(m, t)
        self.perdidas = [p for p in self.perdidas if t - p[0] < 1.0]
        fim = t + self._cfg["dt"] - 1e-9
        entregues = []
        while self._fila and self._fila[0][0] < fim:
            entregues.append(heapq.heappop(self._fila)[2])
        return entregues

    # ---------- falhas forçadas (4.5) ----------
    def cortar(self, alvo):
        """Corta o cabo de um nó ("no-B") ou do servidor ("servidor" = todos os nós)."""
        self.cortados |= set(self.nos) if alvo == "servidor" else {alvo}

    def religar(self, alvo):
        self.cortados -= set(self.nos) if alvo == "servidor" else {alvo}

    def ligado(self, no):
        """O cabo do nó até o servidor (e aos outros nós) está passando?"""
        return no not in self.cortados

    # ---------- modelo de perda (4.1) ----------
    def perda(self, d, obstaculos):
        """Chance de perder uma mensagem a d metros, atravessando tantos obstáculos."""
        return self._perda_margem(self.margem(d, obstaculos))

    def margem(self, d, obstaculos):
        """Sinal recebido menos a sensibilidade (dB). Positivo = sobra; negativo = falta."""
        c = self._cfg
        pl = c["pl0_db"] + 10 * c["expoente_n"] * math.log10(max(d, 1.0)) + obstaculos * c["perda_prateleira_db"]
        return c["potencia_tx_dbm"] - pl - c["sensibilidade_dbm"]

    def _perda_margem(self, margem):
        """Curva em S em volta da sensibilidade: margem 0 = 50%; cada largura_db a mais divide por ~e."""
        x = max(-60.0, min(60.0, margem / self._cfg["largura_db"]))
        return 1.0 / (1.0 + math.exp(x))

    def obstaculos(self, x1, y1, x2, y2):
        """Estantes e paredes entre dois pontos, sem contar a que tem o próprio ponto
        (as âncoras anc-06 e anc-08 ficam presas em cima de estantes)."""
        p = self._planta
        a, b = p._celula(x1, y1), p._celula(x2, y2)
        chave = (a, b) if a <= b else (b, a)
        if chave not in self._obst:
            k = p.prateleiras_entre(x1, y1, x2, y2)
            k -= (p.piso(x1, y1) in OBSTACULOS) + (p.piso(x2, y2) in OBSTACULOS)
            self._obst[chave] = max(0, k)
        return self._obst[chave]

    def _enlace(self, x1, y1, x2, y2):
        """(chance de perder, margem em dB) entre dois pontos."""
        m = self.margem(math.hypot(x2 - x1, y2 - y1), self.obstaculos(x1, y1, x2, y2))
        return self._perda_margem(m), m

    def _melhor_ancora(self, x, y, area):
        """A âncora da área que recebe melhor: (chance de perder, âncora (x, y), margem)."""
        melhor = (1.0, None, -math.inf)
        for _, ax, ay in self._ancoras.get(area, []):
            p, m = self._enlace(x, y, ax, ay)
            if p < melhor[0]:
                melhor = (p, (ax, ay), m)
        return melhor

    # ---------- caminhos ----------
    def _no_de(self, m, t):
        """4.4: nó da área onde a tag acha que está, com margem para não trocar à toa."""
        x, y, id = m["x"], m["y"], m["id"]
        area = self._planta.zona_de(x, y)["area"]
        atual = self.no_de.get(id)
        if area is None or (atual is not None and self.nos[atual]["area"] == area):
            return atual
        if atual is not None and self._fora_da_area(x, y, self.nos[atual]["area"]) <= self._cfg["margem_handover_m"]:
            return atual
        novo = self._no_da_area.get(area)
        if atual is not None:
            self.trocas.append((t, id, atual, novo))
        self.no_de[id] = novo
        return novo

    def _fora_da_area(self, x, y, area):
        """Quantos metros o ponto está fora do retângulo da área (0 se está dentro)."""
        z = self._area[area]
        dx = max(z["x"] - x, 0.0, x - (z["x"] + z["w"]))
        dy = max(z["y"] - y, 0.0, y - (z["y"] + z["h"]))
        return math.hypot(dx, dy)

    def _telemetria(self, m, t):
        x, y = m["x"], m["y"]
        self._pos[m["id"]], self._tipo[m["id"]] = (x, y), m["tipo"]
        no = self._no_de(m, t)
        if no is not None:
            p, ancora, margem = self._melhor_ancora(x, y, self.nos[no]["area"])
            self.enlace[m["id"]] = (no, ancora, margem)
            self._transmite(m, no, p, t, perdida_em=(x, y), prioritaria=bool(m.get("sos")))
        for outro, tipo in self._tipo.items():   # P2P: cada empilhadeira ouve as tags em volta
            if tipo != "empilhadeira":
                continue
            if outro == m["id"]:
                self._transmite(m, outro, 0.0, t, local=True)   # a tag da própria empilhadeira
            else:
                ox, oy = self._pos[outro]
                perto = math.hypot(ox - x, oy - y) < self._cfg["p2p_mostra_perda_m"]
                self._transmite(m, outro, self._enlace(x, y, ox, oy)[0], t,
                                perdida_em=(x, y) if perto else None)

    def _alerta(self, al, t):
        alvo, origem = al["alvo"], al.get("origem")
        if origem == alvo:
            return self._transmite(al, alvo, 0.0, t, local=True)  # a empilhadeira freando a si mesma
        if alvo not in self._pos:
            return self._transmite(al, alvo, 0.0, t)              # tag que o rádio ainda não ouviu
        x, y = self._pos[alvo]
        if origem in self.nos:                                    # nó -> âncoras -> tag
            no = self.enlace.get(alvo, (origem,))[0]
            p = self._melhor_ancora(x, y, self.nos[no]["area"])[0]
        elif origem in self._pos:                                 # tag -> tag (P2P)
            ox, oy = self._pos[origem]
            p = self._enlace(ox, oy, x, y)[0]
        else:
            p = 0.0
        return self._transmite(al, alvo, p, t, perdida_em=(x, y), prioritaria=True)

    def _transmite(self, m, destino, p, t, perdida_em=None, local=False, prioritaria=False):
        """Sorteia se a mensagem chega; se chega, põe a cópia na fila com a hora de chegada.
        local: dentro do mesmo aparelho, sem rádio, sem perda e sem atraso.
        prioritaria: alerta ou SOS, reenviado se perder (4.3). Devolve se chegou."""
        c = self._cfg
        if local:
            return self._enfileira(m, destino, t, 1)
        p = 1 - (1 - p) * (1 - self.perda_extra)
        for tentativa in range(1, (c["tentativas_max"] if prioritaria else 1) + 1):
            envio = t + (tentativa - 1) * c["reenvio_ms"] / 1000
            if self._rnd.random() >= p:
                atraso = max(0.0, self._rnd.gauss(c["atraso_base_ms"], c["atraso_var_ms"])) / 1000
                return self._enfileira(m, destino, envio + atraso, tentativa)
            if perdida_em:
                self.perdidas.append((t, *perdida_em))
        return False

    def _enfileira(self, m, destino, chegada, tentativas):
        copia = {**m, "destino": destino, "chegada": chegada, "tentativas": tentativas}
        heapq.heappush(self._fila, (chegada, next(self._ordem), copia))
        return True
