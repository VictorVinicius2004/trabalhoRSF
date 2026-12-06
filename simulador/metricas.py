"""Nível 8 — Métricas (frente B).

Acompanha a execução e, no fim, gera uma linha com as colunas do C8. Junto com os níveis 2 e 3
e a tela, é o único lugar que pode ler a posição real.

Contrato com o sim.py:
    Metricas()
    metricas.observar(sim, msgs, chegaram, alertas)  -> chamado no fim de cada passo
    metricas.linha()                                 -> dicionário com as colunas do C8

VERSÃO VAZIA (0.2): só conta mensagens enviadas e entregues.
    8.1 coleta completa das métricas
"""


class Metricas:
    def __init__(self):
        self.enviadas = 0
        self.entregues = 0

    def observar(self, sim, msgs, chegaram, alertas):
        self.enviadas += len(msgs)
        self.entregues += len(chegaram)

    def linha(self):
        return {"enviadas": self.enviadas, "entregues": self.entregues}
