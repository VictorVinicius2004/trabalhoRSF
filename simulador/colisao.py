"""Nível 5 — Decisor de colisão P2P (frente B).

Roda no dispositivo de cada empilhadeira: recebe as mensagens das tags próximas, prevê as
posições dos próximos segundos e liga o alerta se alguém vai ficar perto demais.
Só enxerga mensagens C3, nunca a posição real.

Contrato com o sim.py:
    Colisao(cfg)
    colisao.decidir(msgs, t) -> lista de alertas C4

Alerta C4: {"tipo": "alerta", "estado": "ligado"|"desligado", "alvo", "com", "motivo",
            "acao": "frear"|"sinal"|"nenhuma", "origem", "ts"}

VERSÃO VAZIA (0.2): nunca alerta. A versão do esqueleto está em cenarios/esqueleto.py (classe
Decisor) e vira o ponto de partida da tarefa 5.1.
"""


class Colisao:
    def __init__(self, cfg):
        self._cfg = cfg

    def decidir(self, msgs, t):
        return []
