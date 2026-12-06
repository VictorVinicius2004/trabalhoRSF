"""Nível 3 — Sensores e atuadores (frente A).

Transforma a posição real em mensagens de telemetria (C3) e os alertas que voltam (C4) em
freio e sinais. É o único nível, junto com a tela e as métricas, que lê agente.x e agente.y.

Contrato com o sim.py:
    Sensores(cfg, rnd)
    sensores.medir(mundo, t)      -> lista de mensagens C3 enviadas neste passo
    sensores.atuar(mundo, alertas) -> aplica os alertas C4 aos agentes

Mensagem C3: {"id", "tipo", "seq", "ts", "x", "y", "vel", "bateria"}
    metros, segundos de simulação, m/s, %; seq contado por tag, começando em 0.

Feito:  3.1 erro de medição (posição e velocidade) · 3.2 taxa adaptativa · 3.3 bateria por mensagem
Falta:  3.4 botão SOS · 3.5 atuadores (hoje os alertas são ignorados)
"""
import math


def em_risco(a, b):
    """Par que pode colidir: pelo menos um dos dois é empilhadeira (pedestre com pedestre não)."""
    return "empilhadeira" in (a.tipo, b.tipo)


class Sensores:
    def __init__(self, cfg, rnd):
        self._cfg, self._rnd = cfg, rnd
        self._seq = {}                         # id da tag -> próximo seq
        self._ultimo = {}                      # id da tag -> hora do último envio
        self.taxa = {}                         # id da tag -> taxa atual (Hz), a tela pode ler

    def medir(self, mundo, t):
        """As mensagens C3 das tags que enviam neste passo."""
        msgs = []
        for a in mundo:
            if a.bateria <= 0:                 # 3.3: tag descarregada não envia nada
                continue
            taxa = self._taxa(a, mundo)
            self.taxa[a.id] = taxa
            # envia se já passou 1/taxa desde o último envio. A taxa é refeita a cada passo, então
            # quando uma empilhadeira chega perto a tag acelera na hora, sem esperar o envio lento.
            if t - self._ultimo.get(a.id, -math.inf) >= 1 / taxa - 1e-9:
                self._ultimo[a.id] = t
                msgs.append(self._mensagem(a, t))
        return msgs

    def _taxa(self, a, mundo):
        """3.2 (RF03): taxa rápida se houver risco a menos de distancia_troca_m, senão lenta.
        Usa a posição real porque representa a medição de distância que o chip UWB faz sozinho,
        entre tags, sem passar pela rede. É por isso que o nível 3 pode ler a posição real."""
        c = self._cfg
        perto = any(math.hypot(a.x - o.x, a.y - o.y) < c["distancia_troca_m"]
                    for o in mundo if o is not a and em_risco(a, o))
        return c["taxa_rapida_hz"] if perto else c["taxa_lenta_hz"]

    def _mensagem(self, a, t):
        """3.1: uma tag nunca sabe a posição exata. x e y recebem um erro sorteado da normal
        com desvio erro_posicao_m, e a velocidade um erro com desvio erro_vel."""
        e_pos, e_vel, g = self._cfg["erro_posicao_m"], self._cfg["erro_vel"], self._rnd.gauss
        seq = self._seq.get(a.id, 0)
        self._seq[a.id] = seq + 1
        # 3.3: cada envio gasta bateria; a mensagem leva a carga que sobrou, e o nó decide o que é "baixa"
        a.bateria = max(0.0, a.bateria - self._cfg["consumo_por_msg"])
        return {
            "id": a.id,
            "tipo": a.tipo,
            "seq": seq,
            "ts": round(t, 6),
            "x": a.x + g(0, e_pos),
            "y": a.y + g(0, e_pos),
            "vel": max(0.0, a.vel + g(0, e_vel)),   # velocidade é módulo: nunca negativa
            "bateria": a.bateria,
        }

    def atuar(self, mundo, alertas):
        pass
