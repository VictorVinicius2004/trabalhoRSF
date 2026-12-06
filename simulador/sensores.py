"""Nível 3 — Sensores e atuadores (frente A).

Transforma a posição real em mensagens de telemetria (C3) e os alertas que voltam (C4) em
freio e sinais. É o único nível, junto com a tela e as métricas, que lê agente.x e agente.y.

Contrato com o sim.py:
    Sensores(cfg, rnd)
    sensores.medir(mundo, t)      -> lista de mensagens C3 enviadas neste passo
    sensores.atuar(mundo, alertas) -> aplica os alertas C4 aos agentes

Mensagem C3: {"id", "tipo", "seq", "ts", "x", "y", "vel", "bateria"}
    metros, segundos de simulação, m/s, %; seq contado por tag, começando em 0.

Feito:  3.1 erro de medição (posição e velocidade)
Falta:  3.2 taxa adaptativa (hoje toda tag envia a cada passo) · 3.3 bateria por mensagem
        3.4 botão SOS · 3.5 atuadores (hoje os alertas são ignorados)
"""


class Sensores:
    def __init__(self, cfg, rnd):
        self._cfg, self._rnd = cfg, rnd
        self._seq = {}                         # id da tag -> próximo seq

    def medir(self, mundo, t):
        """Uma mensagem C3 por tag que envia neste passo."""
        return [self._mensagem(a, t) for a in mundo]

    def _mensagem(self, a, t):
        """3.1: uma tag nunca sabe a posição exata. x e y recebem um erro sorteado da normal
        com desvio erro_posicao_m, e a velocidade um erro com desvio erro_vel."""
        e_pos, e_vel, g = self._cfg["erro_posicao_m"], self._cfg["erro_vel"], self._rnd.gauss
        seq = self._seq.get(a.id, 0)
        self._seq[a.id] = seq + 1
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
