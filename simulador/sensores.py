"""Nível 3 — Sensores e atuadores (frente A).

Transforma a posição real em mensagens de telemetria (C3) e os alertas que voltam (C4) em
freio e sinais. É o único nível, junto com a tela e as métricas, que lê agente.x e agente.y.

Contrato com o sim.py:
    Sensores(cfg, rnd)
    sensores.medir(mundo, t)      -> lista de mensagens C3 enviadas neste passo
    sensores.atuar(mundo, alertas) -> aplica os alertas C4 aos agentes

Mensagem C3: {"id", "tipo", "seq", "ts", "x", "y", "vel", "bateria"}
    metros, segundos de simulação, m/s, %; seq contado por tag, começando em 0.

VERSÃO VAZIA (0.2): toda tag envia a posição exata a cada passo e os alertas são ignorados.
    3.1 erro de medição · 3.2 taxa adaptativa · 3.3 bateria por mensagem
    3.4 botão SOS · 3.5 atuadores (freio, buzzer, LED)
"""


class Sensores:
    def __init__(self, cfg, rnd):
        self._cfg, self._rnd = cfg, rnd
        self._seq = {}                         # id da tag -> próximo seq

    def medir(self, mundo, t):
        msgs = []
        for a in mundo:
            seq = self._seq.get(a.id, 0)
            self._seq[a.id] = seq + 1
            msgs.append({"id": a.id, "tipo": a.tipo, "seq": seq, "ts": round(t, 6),
                         "x": a.x, "y": a.y, "vel": a.vel, "bateria": a.bateria})
        return msgs

    def atuar(self, mundo, alertas):
        pass
