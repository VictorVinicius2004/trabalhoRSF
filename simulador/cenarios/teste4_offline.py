"""Teste 4 · Borda offline: os testes 1 e 3 juntos, com o servidor fora do ar por 60 s.

O cabo de todos os nós até o servidor é cortado aos 5 s e religado aos 65 s. Nesse intervalo
acontecem o cruzamento cego (~10,9 s) e a invasão da zona restrita. Os alertas não dependem do
servidor (são decididos na tag e no nó), e os eventos têm de chegar ao banco depois que o cabo
volta, sem nenhum repetido (fila offline, 5.5).

Rodar:  uv run simulador_2d.py --cenario teste4_offline --velocidade 4
"""
from cenarios import teste1_cruzamento, teste3_nr33

ROTEIRO = {
    "agentes": teste1_cruzamento.ROTEIRO["agentes"] + teste3_nr33.ROTEIRO["agentes"],
    "eventos": teste3_nr33.ROTEIRO["eventos"] + [(5.0, "corta", "servidor"), (65.0, "religa", "servidor")],
}

DURACAO_S = 140.0
DESCRICAO = "Testes 1 e 3 juntos, com o cabo nó–servidor cortado dos 5 aos 65 s"
PASSA_QUANDO = "Nenhum alerta perdido durante a queda, e 100% dos eventos no banco depois, sem duplicados"
