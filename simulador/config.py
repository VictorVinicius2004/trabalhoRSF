"""Todos os números que outra parte do grupo vai decidir ficam aqui, um bloco por nível.

Cada nível recebe só o seu bloco (ex.: Radio(RADIO)), nunca o arquivo inteiro.
Quando uma parte confirmar um valor, troca-se o número aqui e o código não muda.

Valores marcados "Parte 4, provisório": a dupla decidiu enquanto a Parte 3 não responde.
A justificativa de cada um está no plano, em "Sugestões da Parte 4 para a Parte 3".
Se a Parte 3 decidir diferente, troca-se aqui.
"""

# Simulação (só o sim.py lê este bloco)
CONFIG = {
    "dt": 0.1,               # duração de 1 passo (s): 10 passos por segundo
    "semente": 42,           # mesma semente = mesmo sorteio = mesmo resultado
}

# Nível 3: sensores e atuadores (sensores.py, frente A)
SENSORES = {
    "erro_posicao_m": 0.15,  # Parte 1 decide (UWB fica perto de 0,1 a 0,3 m)
    "erro_vel": 0.1,         # m/s, desvio do erro da velocidade medida (provisório, Parte 1)
    # coleta adaptativa (RF03): rápido perto de risco, devagar longe. Parte 1 decide.
    # A taxa rápida não passa de 1/dt (10 Hz), porque a simulação anda de 0,1 em 0,1 s.
    "taxa_rapida_hz": 10,
    "taxa_lenta_hz": 1,
    "distancia_troca_m": 10.0,  # provisório: ~3 s de empilhadeira + pedestre se aproximando
    # % de bateria gasto por mensagem (provisório, Parte 1): 1 Hz o turno todo (8 h) gasta ~6%,
    # 10 Hz o turno todo gasta ~58%. Uma tag sem bateria para de enviar.
    "consumo_por_msg": 0.0002,
    "tempo_reacao_s": 1.0,   # Parte 4, provisório: pedestre leva 1 s para reagir ao alerta (3.5)
}

# Nível 4: rede sem fio (radio.py, frente A). Modelo log-distância; todos provisórios, Parte 1 decide.
# Com estes números: ~1% de perda a 20 m sem obstáculo, ~27% a 40 m, ~38% a 10 m com 2 estantes.
RADIO = {
    "pl0_db": 48.0,               # perda a 1 m (UWB canal 5, 6,5 GHz, espaço livre)
    "expoente_n": 2.5,            # ~2 em espaço aberto, mais em galpão com metal
    "perda_prateleira_db": 8.0,   # cada estante ou parede atravessada
    "potencia_tx_dbm": -10.0,
    "sensibilidade_dbm": -100.0,
    "largura_db": 2.0,            # quão de repente a perda sobe perto da sensibilidade
    "atraso_base_ms": 10.0,       # 4.2: atraso médio de uma entrega pelo rádio
    "atraso_var_ms": 5.0,         # desvio do atraso (normal, nunca negativo)
    "tentativas_max": 3,          # 4.3: alerta ou SOS perdido é enviado até 3 vezes (QoS 1)
    "reenvio_ms": 20.0,           # espera antes de cada nova tentativa
    "margem_handover_m": 1.0,     # 4.4: só troca de nó 1 m depois da fronteira da área
    "perda_extra": 0.0,           # 4.5: perda somada à do modelo (o teste 5 usa 0; 0,1; 0,3; 0,5)
    "p2p_mostra_perda_m": 10.0,   # só para a tela: perdas P2P entre tags mais perto que isso viram X
}

# Nível 5: decisor de colisão P2P (colisao.py, frente B)
COLISAO = {
    "raio_critico_m": 2.0,   # Parte 4, provisório: acima da colisão (1,5 m) e abaixo da rota paralela (2,5-3 m)
    "horizonte_s": 3.0,      # Parte 4, provisório: frear de 2,5 m/s leva 1,25 s
    "janela_vel_s": 2.0,     # velocidade = quanto andou nos últimos 2 s
    "segura_alerta_s": 1.0,  # Parte 4, provisório: alerta fica ligado pelo menos 1 s
}

# Nível 5: nós de borda (borda.py, frente B)
BORDA = {
    "timeout_tag_s": 3.0,          # Parte 4, provisório: 3 envios lentos perdidos = tag sem sinal
    "tempo_max_confinado_s": 120,  # Parte 4, provisório: só para a demonstração (NR-33: vem da permissão de entrada)
    "lotacao_max": 2,              # Parte 4, provisório: pessoas no espaço confinado
    "limite_bateria": 20.0,        # Parte 4, provisório: % abaixo do qual gera bateria_baixa
    "amostra_s": 5.0,              # 6.1: o nó manda ao servidor uma posição por tag a cada 5 s (mapa de calor)
}

# Nível 7: por onde as mensagens passam (borda.novo_barramento)
BARRAMENTO = {
    "tipo": "memoria",             # "memoria" (padrão, sem Docker) ou "mqtt" (7.2: precisa do Mosquitto)
    "host": "localhost",           # no-a do docker/docker-compose.yml
    "porta": 1883,
    # 7.3: um broker por área, como no docker/docker-compose.yml (sim.py --mqtt, servicos.py)
    "brokers": {"A": "localhost:1883", "B": "localhost:1884", "C": "localhost:1885"},
}

# Nível 6: servidor e banco (servidor.py, frente B)
SERVIDOR = {
    "banco": ":memory:",           # ou um arquivo, ex. "resultados/teste3.db"
    # 6.2: a origem da configuração (C6) que vai aos nós no início e a cada mudança
    "permissoes": {"ped-03": ["restrita"]},   # o mesmo "autorizados" do mapa
    "limites": {},                 # vazio: os nós usam o bloco BORDA; a Parte 3 pode sobrescrever
}

# Nível 8: métricas (metricas.py, frente B; a 8.1 passa este bloco para Metricas)
# Colisão = o pedestre (um círculo) encosta no corpo da empilhadeira (um retângulo que gira com
# ela). De frente isso dá ~1,65 m de centro a centro; de lado, ~0,9 m. As medidas são as do
# desenho em tela.py. Parte 4, provisório.
METRICAS = {
    "corpo_empilhadeira_m": {"frente": 1.3, "tras": 1.0, "lado": 0.55},   # do centro: garfo, traseira, meia largura
    "raio_pedestre_m": 0.35,
}

# Nível 2: pessoas e empilhadeiras (só agentes.py lê este bloco)
AGENTES = {
    # True: pessoas e operadores reagem ao que conseguem VER (nunca através de prateleiras).
    # False: ninguém reage a ninguém, o pior caso usado nos testes.
    "atentos": True,
    "empilhadeiras": 3,
    # funções dos pedestres, na ordem ped-01, ped-02, ...; ped-03 é da manutenção,
    # o único autorizado na zona restrita
    "pedestres": ["conferente", "separador", "manutencao", "separador",
                  "conferente", "separador", "separador", "separador"],
    "empilhadeira": {
        "vel_max": 2.5,         # m/s (9 km/h); Parte 4, provisório: mantido até a Parte 3 confirmar
        "vel_cruzamento": 1.5,  # m/s ao passar por cruzamentos
        "vel_doca": 1.0,        # m/s manobrando na doca
        "vel_curva_min": 0.8,   # m/s numa curva fechada
        "acel": 0.8,            # m/s²
        "desac": 1.5,           # m/s², frenagem normal (curvas, chegada)
        "freio": 2.0,           # m/s², frenagem de alerta
        "pausa_s": (6, 12),     # tempo carregando ou guardando um palete
        "ve_ate_m": 8.0,        # até que distância o operador enxerga alguém à frente
    },
    "pedestre": {
        "vel_max": 1.3,         # m/s; cada pessoa sorteia ±15% em volta disso
        "variacao": 0.15,
        "vel_curva_min": 0.6,
        "acel": 1.5,
        "desac": 2.0,
        "freio": 3.0,
        "pausa_s": (5, 20),     # tempo trabalhando em cada posto
        "ve_ate_m": 5.0,        # até que distância a pessoa percebe uma empilhadeira
    },
}
