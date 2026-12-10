"""Teste 2 · Rota paralela (falso alarme).

Pedestre na passarela e empilhadeira no corredor principal, indo para o mesmo lado, a 2,75 m
um do outro (centro a centro) por ~18 s. Nunca chegam mais perto que isso: qualquer alerta de
colisão aqui é falso alarme (RF04: ignorar deslocamentos paralelos seguros).

A empilhadeira vai a 1,5 m/s (a velocidade dos cruzamentos) para ficar perto do pedestre, que
anda a 1,3 m/s; ela o ultrapassa devagar. Os dois estão desatentos.

Rodar:  uv run simulador_2d.py --cenario teste2_paralelo
"""
ROTEIRO = {
    "agentes": [
        {"id": "emp-01", "tipo": "empilhadeira", "inicio": [2.0, 12.0], "tarefas": [[30.0, 12.0]],
         "atentos": False, "vel_max": 1.5},
        {"id": "ped-01", "tipo": "pedestre", "funcao": "separador", "inicio": [2.0, 14.75],
         "tarefas": [[30.0, 14.75]], "atentos": False},
    ],
}

DURACAO_S = 25.0
DESCRICAO = "Pedestre na passarela e empilhadeira no corredor, lado a lado a 2,75 m por ~18 s"
PASSA_QUANDO = "No máximo 5% de falsos alarmes (execuções com alerta de colisão)"
