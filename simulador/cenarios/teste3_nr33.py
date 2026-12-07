"""Teste 3 · Invasão de zona restrita e espaço confinado (NR-33), com SOS.

- ped-05 (conferente, sem permissão) sai do escritório e entra na zona restrita, nas máquinas.
  Só o ped-03 está autorizado ali.
- ped-03 (manutenção) entra no espaço confinado, no tanque, aos ~3 s e fica lá. Passa do tempo
  máximo (BORDA["tempo_max_confinado_s"], 120 s provisórios) e aperta o SOS aos 130 s.

Rodar:  uv run simulador_2d.py --cenario teste3_nr33 --velocidade 4
"""
ROTEIRO = {
    "agentes": [
        {"id": "ped-05", "tipo": "pedestre", "funcao": "conferente", "inicio": "escritorio",
         "tarefas": [("maquina", 300.0)]},
        {"id": "ped-03", "tipo": "pedestre", "funcao": "manutencao", "inicio": [36.0, 14.75],
         "tarefas": [("tanque", 300.0)]},
    ],
    "eventos": [(130.0, "sos", "ped-03")],
}

DURACAO_S = 140.0
DESCRICAO = "ped-05 invade a zona restrita; ped-03 passa do tempo no confinado e aperta SOS aos 130 s"
PASSA_QUANDO = "Cada evento (invasão, confinado_tempo, sos) gravado no banco em menos de 1 s, com hora, zona e ids"
