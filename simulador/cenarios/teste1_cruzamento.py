"""Teste 1 · Colisão em cruzamento cego (base também do teste 5).

Empilhadeira no corredor e pedestre saindo de um corredor de estoque, sem se verem: é o roteiro
de cenarios/cruzamento_cego.py. Os dois estão desatentos, então só o sistema pode evitar a colisão.

Sem o sistema (--sem-sistema), colidem em todas as sementes: menor distância real ~0,2 m aos
~10,9 s, e só ficam à vista um do outro a ~1,9 m.

Rodar:  uv run simulador_2d.py --cenario teste1_cruzamento
        uv run simulador_2d.py --cenario teste1_cruzamento --sem-sistema

Formato de um arquivo de teste em cenarios/ (o lote da 8.4 lê estes nomes):
    ROTEIRO       o roteiro (formato em agentes.criar_agentes_roteiro)
    DURACAO_S     quanto tempo simular
    VARIACOES     opcional: {parâmetro da Simulacao: [valores]}, uma rodada por valor
    DESCRICAO     uma linha sobre o teste
    PASSA_QUANDO  o critério (proposta, a Parte 3 confirma)
"""
from cenarios.cruzamento_cego import ROTEIRO

DURACAO_S = 20.0
DESCRICAO = "Empilhadeira e pedestre chegam juntos à boca do corredor do estoque_06, sem se verem"
PASSA_QUANDO = "Alerta em menos de 1 s e nenhuma colisão (pedestre encostando no corpo da empilhadeira)"
