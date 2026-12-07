"""Roteiro: cruzamento cego na boca do corredor de estoque (base dos testes 1 e 5).

A empilhadeira sai da doca 2 pelo corredor principal e vira no corredor de estoque do
estoque_06. O separador está dentro desse mesmo corredor, no picking_03, e desce para a
conferência. As estantes escondem um do outro até a boca do corredor (x ≈ 19 m, y ≈ 11 m).

Com os dois desatentos e sem o sistema, eles chegam juntos aos ~10,9 s: a menor distância
real fica em ~0,2 m, e só ficam à vista um do outro uns 0,8 s antes, a ~1,9 m.
A hora de partida do pedestre (5,5 s) é o que acerta o encontro.

É o roteiro do teste 1 (cenarios/teste1_cruzamento.py).

Rodar:  uv run simulador_2d.py --cenario cruzamento_cego
        uv run sim.py --cenario cruzamento_cego --segundos 30

Formato de um roteiro (lido por agentes.criar_agentes_roteiro):
    "agentes": um dicionário por agente: id, tipo, inicio, tarefas e, opcionais,
               funcao, parte_em_s, atentos, vel_max, espera_s
    "eventos": opcional, [(hora_s, tipo, alvo), ...], ex. (30.0, "sos", "ped-03");
               quem trata os eventos são as tarefas 3.4 (sos) e 4.5 (corta, religa)
"""

ROTEIRO = {
    "agentes": [
        {"id": "emp-01", "tipo": "empilhadeira", "inicio": "doca_2",
         "tarefas": ["estoque_06"], "atentos": False},
        {"id": "ped-01", "tipo": "pedestre", "funcao": "separador", "inicio": "picking_03",
         "parte_em_s": 5.5, "tarefas": ["conferencia"], "atentos": False},
    ],
}
