"""Nível 5 — Nós de borda (frente B).

Um nó por área (A, B, C). Guarda o estado de cada tag e aplica as regras de zona restrita,
espaço confinado, SOS, tag sem sinal e bateria baixa. Só enxerga mensagens C3.

Contrato com o sim.py:
    NoBorda(info, planta, cfg)     info = um item de planta.nos(): {"id", "area", "x", "y"}
    no.processar(msgs, t) -> (alertas C4, eventos C5)

VERSÃO VAZIA (0.2): recebe tudo e não decide nada. Enquanto o rádio não escolhe o nó (4.4),
cada nó recebe todas as mensagens.
    5.2 barramento (C7) e estado das tags · 5.3 zonas · 5.4 SOS e falhas
    5.5 fila offline · 5.6 configuração com versão (C6) · 5.7 handover
"""


class NoBorda:
    def __init__(self, info, planta, cfg):
        self.id, self.area = info["id"], info["area"]
        self._planta, self._cfg = planta, cfg

    def processar(self, msgs, t):
        return [], []
