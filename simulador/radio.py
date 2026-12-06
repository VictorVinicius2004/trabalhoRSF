"""Nível 4 — Rede sem fio (frente A).

Decide, para cada mensagem, se ela chega e quando. Não simula ondas, só o efeito delas:
perda e atraso. Usa a planta (C1) para distância, prateleiras no caminho, âncoras e nós.

Contrato com o sim.py:
    Radio(planta, cfg, rnd)
    radio.entregar(msgs, t) -> mensagens que chegaram neste passo

VERSÃO VAZIA (0.2): toda mensagem chega na hora, sem perda.
    4.1 perda por distância e prateleiras · 4.2 atraso · 4.3 reenvio de alertas (QoS 1)
    4.4 escolha do nó e handover (acrescenta o destino) · 4.5 falhas forçadas
"""


class Radio:
    def __init__(self, planta, cfg, rnd):
        self._planta, self._cfg, self._rnd = planta, cfg, rnd

    def entregar(self, msgs, t):
        return list(msgs)
