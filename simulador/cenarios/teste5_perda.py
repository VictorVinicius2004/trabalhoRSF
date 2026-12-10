"""Teste 5 · Perda de pacote: o cruzamento cego do teste 1 com cada vez mais perda.

O mesmo roteiro do teste 1, rodado com a perda extra do rádio (4.5) em 0, 10, 30 e 50%,
somada à perda do modelo. O resultado é uma curva: até que perda o sistema ainda protege.

Rodar:  uv run simulador_2d.py --cenario teste5_perda --perda-extra 0.3
"""
from cenarios.teste1_cruzamento import ROTEIRO

VARIACOES = {"perda_extra": [0.0, 0.1, 0.3, 0.5]}
DURACAO_S = 20.0
DESCRICAO = "Cruzamento cego do teste 1 com perda extra de 0, 10, 30 e 50%"
PASSA_QUANDO = "\"Ainda protege\" = pelo menos 95% das execuções sem colisão; o resultado é a maior perda em que isso vale"
