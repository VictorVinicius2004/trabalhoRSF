"""Nível 6 — Servidor, banco e painel (frente B).

Não decide nenhum alerta: guarda eventos, é a origem da configuração e alimenta o painel.

Contrato com o sim.py:
    Servidor(cfg)
    servidor.gravar(evento) -> True quando gravou (a confirmação que o nó espera)
    servidor.resumo()       -> dicionário com o que o painel mostra (6.3)

VERSÃO VAZIA (0.2): guarda os eventos numa lista, sem banco.
    6.1 SQLite e gravar() · 6.2 origem da configuração · 6.3 resumo para o painel
"""


class Servidor:
    def __init__(self, cfg):
        self._cfg = cfg
        self.eventos = []

    def gravar(self, evento):
        self.eventos.append(evento)
        return True

    def resumo(self):
        return {"eventos": self.eventos[-10:]}
