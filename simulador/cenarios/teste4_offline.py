"""Teste 4 · Borda offline: os testes 1 e 3 juntos, com o servidor fora do ar por 60 s.

O cabo de todos os nós até o servidor é cortado aos 5 s e religado aos 65 s. Nesse intervalo
acontecem o cruzamento cego (~10,9 s) e a invasão da zona restrita. Os alertas não dependem do
servidor (são decididos na tag e no nó), e os eventos têm de chegar ao banco depois que o cabo
volta, sem nenhum repetido (fila offline, 5.5).

O ped-05 sai do escritório aos 20 s, e não em t = 0 como no teste 3: partindo junto, o caminho
dele até as máquinas cruzava o da empilhadeira (~13 s), e o teste passava a medir esse encontro
extra em vez da queda do servidor. Saindo aos 20 s, ele invade a zona restrita aos ~53 s, ainda
com o cabo cortado.

Rodar:  uv run simulador_2d.py --cenario teste4_offline --velocidade 4
"""
import copy

from cenarios import teste1_cruzamento, teste3_nr33

AGENTES_3 = copy.deepcopy(teste3_nr33.ROTEIRO["agentes"])
for a in AGENTES_3:
    if a["id"] == "ped-05":
        a["parte_em_s"] = 20.0

ROTEIRO = {
    "agentes": teste1_cruzamento.ROTEIRO["agentes"] + AGENTES_3,
    "eventos": teste3_nr33.ROTEIRO["eventos"] + [(5.0, "corta", "servidor"), (65.0, "religa", "servidor")],
}

DURACAO_S = 140.0
DESCRICAO = "Testes 1 e 3 juntos, com o cabo nó–servidor cortado dos 5 aos 65 s"
PASSA_QUANDO = "Nenhum alerta perdido durante a queda, e 100% dos eventos no banco depois, sem duplicados"
