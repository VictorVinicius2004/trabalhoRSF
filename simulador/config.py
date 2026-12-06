CONFIG = {
    "dt": 0.1,               # duração de 1 passo (s): 10 passos por segundo
    "semente": 42,           # mesma semente = mesmo sorteio = mesmo resultado
    "erro_posicao_m": 0.15,  # Parte 1 decide (UWB fica perto de 0,1 a 0,3 m)
    "perda_pacote": 0.05,    # Parte 1 decide (5% dos pacotes somem)
    "raio_critico_m": 1.5,   # Parte 3 decide (provisório)
    "horizonte_s": 3.0,      # Parte 3 decide (provisório)
    "janela_vel_s": 2.0,     # velocidade = quanto andou nos últimos 2 s
    "segura_alerta_s": 1.0,  # Parte 3 decide: alerta fica ligado pelo menos 1 s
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
        "vel_max": 2.5,         # m/s (9 km/h); o limite real é regra da empresa, a Parte 3 confirma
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
