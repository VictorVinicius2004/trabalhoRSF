# Pedestres × empilhadeiras: simulador do sistema de alerta

Trabalho de **Redes sem Fio** (Prof. Felipe Mota, IFNMG Campus Januária). A proposta é uma
solução IoT para um galpão: pedestres e empilhadeiras usam tags que informam a posição, e o
sistema avisa os dois quando há risco de colisão. Ele também vigia a zona restrita e o espaço
confinado (NR-33).

Este repositório guarda a parte 4 do trabalho: um simulador em Python que monta o sistema de
baixo para cima, nível por nível. Assim, os 5 testes do trabalho rodam com 50 sementes cada e
dão números, não só uma demonstração.

![Cruzamento cego: a empilhadeira freia e o pedestre recebe o alerta](imagens/tela_cruzamento.png)

*Teste 4 aos 8 s: a empilhadeira e o pedestre não se veem por causa das estantes. O decisor
prevê a colisão, a empilhadeira freia e a tag do pedestre recebe o alerta. O servidor está fora
do ar ("sem servidor"), mas o alerta não depende dele.*

---

## Sumário

- [Como rodar](#como-rodar)
- [A janela do simulador](#a-janela-do-simulador)
- [Como o simulador é montado](#como-o-simulador-é-montado)
- [Os 5 testes](#os-5-testes)
- [MQTT e Docker (nível 7)](#mqtt-e-docker-nível-7)
- [Testes automáticos](#testes-automáticos)
- [Configuração](#configuração)
- [Pastas](#pastas)

---

## Como rodar

**Precisa de:** Python 3.12 ou mais novo e o [uv](https://docs.astral.sh/uv/). O Docker só é
necessário para o nível 7.

```bash
git clone git@github.com:VictorVinicius2004/trabalhoRSF.git
cd trabalhoRSF/simulador
uv sync                                  # instala as bibliotecas do uv.lock (pygame-ce, matplotlib, pandas, paho-mqtt)
uv run simulador_2d.py                   # abre a janela: o galpão num turno normal, com tarefas sorteadas
```

Com um roteiro fixo, um dos 5 testes, por exemplo:

```bash
uv run simulador_2d.py --cenario teste1_cruzamento
uv run simulador_2d.py --cenario teste4_offline --velocidade 4
uv run simulador_2d.py --cenario teste1_cruzamento --sem-sistema      # sem alertas: a colisão acontece
```

| Opção | O que faz |
|---|---|
| `--cenario NOME` | roteiro fixo de `cenarios/` (sem ela, as tarefas são sorteadas) |
| `--semente N` | outra semente; a mesma semente sempre dá a mesma rodada (padrão 42) |
| `--velocidade V` | começa em 1×, 2×, 4× ou 8× |
| `--sem-sistema` | a rede funciona, mas nenhum alerta chega às pessoas e às empilhadeiras |
| `--perda-extra P` | soma uma perda ao rádio, por exemplo `0.3` = 30% (teste 5) |
| `--sem-som` | sem o som dos alertas |
| `--segundos N` | para depois de N segundos simulados |
| `--gravar PASTA` | não abre janela; salva um quadro PNG a cada 0,5 s (para montar vídeo) |

Sem janela, o mesmo cálculo e o mesmo resultado (o `sim.py` e a janela chegam ao mesmo estado
com a mesma semente):

```bash
uv run sim.py --cenario teste1_cruzamento        # posições finais e a linha de métricas
```

## A janela do simulador

| Tecla | O que faz |
|---|---|
| `espaço` | pausa |
| `1` `2` `4` `8` | velocidade |
| clique | escolhe um pedestre |
| `S` | aperta o SOS do pedestre escolhido |
| `P` | dá ou tira a permissão da zona restrita do pedestre escolhido (vai aos nós como configuração nova) |
| `D` | derruba e religa o servidor (corta o cabo de todos os nós) |
| `R` | mostra o rádio: por qual nó cada tag fala, e as mensagens perdidas |
| `L` | troca o painel de nós e eventos pela legenda |
| `C` | mostra as rotas |
| `M` | liga e desliga o som |
| `ESC` | sai |

No mapa aparecem as áreas A, B e C, um nó de borda por área, os corredores e as estantes, a
zona restrita e o confinado (NR-33). Os alertas aparecem como um anel vermelho em volta de quem
foi avisado, com o motivo escrito embaixo. À direita fica cada agente com velocidade e estado,
os nós com a fila de eventos esperando o servidor e os últimos eventos gravados no banco.

![Invasão da zona restrita, com o rádio ligado](imagens/tela_invasao_radio.png)

*Teste 4 aos 56 s, com `R` ligado: as linhas tracejadas mostram por qual nó cada tag fala. O
ped-05 entrou na zona restrita sem permissão e o nó C disparou o alerta de invasão.*

## Como o simulador é montado

Oito níveis, cada um usando só o de baixo. Cada nível tem um contrato (C1 a C8: o formato das
mensagens e as funções que um nível oferece ao outro). Assim, cada parte foi escrita e testada
separadamente.

| Nível | Arquivo | O que faz |
|---|---|---|
| 1 · planta | `planta.py`, `mapa/` | o galpão (feito no Tiled): áreas, corredores, estantes, zonas, rotas com A* |
| 2 · agentes | `agentes.py` | pedestres e empilhadeiras andando, freando e reagindo ao que veem |
| 3 · sensores | `sensores.py` | a tag mede a posição com erro (0,15 m), muda a taxa (1 ou 10 Hz) perto de risco, gasta bateria, tem SOS e executa o alerta (o pedestre para, a empilhadeira freia) |
| 4 · rádio | `radio.py` | perda pela distância e pelas estantes (log-distância), atraso, até 3 tentativas para alerta e SOS, handover entre nós, corte do cabo |
| 5 · decisão | `colisao.py`, `borda.py` | o decisor de colisão (velocidade por mínimos quadrados e previsão de 3 s) e o nó de borda (zonas, confinado, SOS, tag sem sinal, bateria, fila offline, configuração com versão) |
| 6 · servidor | `servidor.py` | banco SQLite com os eventos, a origem da configuração e o painel |
| 7 · MQTT | `borda.py`, `servicos.py`, `docker/` | o mesmo sistema com Mosquitto de verdade, cada nó e o servidor num container |
| 8 · métricas | `metricas.py`, `cenarios/`, `testes/` | os 5 testes, o lote de 50 sementes, a tabela e os gráficos |

**Uma regra vale para todos os níveis:** só os níveis 2 e 3, a tela e as métricas conhecem a
posição real de cada um. O rádio, o decisor e os nós trabalham com a posição medida pela tag,
com erro, como no galpão de verdade.

**A cada passo de 0,1 s:**
1. Os agentes andam.
2. As tags medem a posição.
3. O rádio entrega o que conseguir.
4. O decisor de colisão e os nós aplicam as regras.
5. O nó manda os eventos ao servidor, se o cabo estiver ligado; se não, guarda na fila.
6. Os alertas voltam pelo rádio até as tags.
7. Quem recebeu o alerta reage.

## Os 5 testes

Cada teste é um roteiro em `cenarios/`, rodado com as sementes 1 a 50. Resultados atuais
(`simulador/resultados/tabela.csv`):

| Teste | O que acontece | Passa quando | Resultado |
|---|---|---|---|
| 1 · Cruzamento cego | empilhadeira no corredor e pedestre saindo de um corredor de estoque, sem se verem | alerta em menos de 1 s e nenhuma colisão | 49 de 50; nenhuma colisão. **Sem o sistema: 50 colisões em 50** |
| 2 · Rota paralela | pedestre na passarela e empilhadeira no corredor, lado a lado a 2,75 m | no máximo 5% de falsos alarmes | 50 de 50, nenhum falso alarme |
| 3 · Invasão e SOS (NR-33) | o ped-05 entra na zona restrita; o ped-03 passa do tempo no confinado e aperta SOS | cada evento gravado no banco em menos de 1 s | 50 de 50 |
| 4 · Borda offline | os testes 1 e 3 juntos, com o servidor fora dos 5 aos 65 s | nenhum alerta perdido, e 100% dos eventos no banco depois, sem repetidos | 50 de 50 |
| 5 · Perda de pacotes | o cruzamento do teste 1 com perda extra de 0, 10, 30 e 50% | ainda protege = pelo menos 95% sem colisão | 50, 50, 50 e 48 de 50: **ainda protege com 50% de perda** |

Para rodar de novo e refazer a tabela e os gráficos:

```bash
uv run testes/rodar_lote.py                          # todos (uma semente por núcleo do processador)
uv run testes/rodar_lote.py teste1 --sementes 5      # só um, rápido
uv run testes/rodar_lote.py teste1 --sem-sistema     # a prova de que o cenário é perigoso
uv run testes/graficos.py                            # resultados/tabela.csv e os .png
```

Cada execução vira uma linha de métricas em `resultados/<teste>.csv`, com estas colunas:

| Coluna | O que mede |
|---|---|
| `alertou` | houve alerta |
| `atraso_alerta_s` | tempo entre o risco surgir e o alerta chegar |
| `menor_dist_real_m` | menor distância real entre os dois |
| `colisao` | o pedestre encostou no corpo da empilhadeira |
| `falsos_alarmes` | alertas sem risco real |
| `pacotes_perdidos` | mensagens que o rádio não entregou |
| `eventos_gerados`, `eventos_no_banco` | eventos criados pelos nós e quantos chegaram ao banco |

## MQTT e Docker (nível 7)

Por padrão, as mensagens entre os nós andam por um barramento em memória, rápido e sem
dependências. O nível 7 troca esse barramento por um **Mosquitto de verdade**, sem mudar
nenhuma regra:

- **Um broker por área.** O broker A fala com o B e o B com o C, por bridges, como as áreas do
  galpão. Pela bridge passam só handover, heartbeat e configuração; posições e eventos ficam na
  área.
- **Cada nó e o servidor num container** (a parte emulada do projeto). O simulador, no seu
  computador, publica as tags nos brokers e recebe os alertas de volta.

Precisa do Docker com o plugin compose. Rode os comandos a partir da **raiz do repositório**:

```bash
bash docker/testar_bridges.sh        # 7.1: sobe os 3 brokers e confere o que passa e o que não passa pelas bridges
bash docker/queda_servidor.sh        # 7.3: teste 4 em tempo real, com o servidor PARADO de verdade dos 5 aos 65 s
docker compose -f docker/docker-compose.yml down -v      # desce tudo e apaga o banco
```

O `queda_servidor.sh` leva uns 3 minutos. Ele mostra cada alerta que chega com o servidor fora
e, no fim, confere três coisas:
- a fila de cada nó esvaziou;
- cada nó tem no banco o que gerou;
- os eventos são os mesmos da rodada em memória.

Para rodar os testes do nó pelo Mosquitto (7.2), com os brokers no ar:

```bash
cd simulador
RSF_BARRAMENTO=mqtt uv run python -m unittest testes.test_borda -v
```

**Tópicos principais:**

| Tópico | De → para |
|---|---|
| `galpao/<area>/tag/<id>/posicao` | tag → nó |
| `galpao/<area>/evento/<tipo>` | nó → servidor |
| `galpao/<area>/alerta` | nó → tags |
| `galpao/<area>/handover` | nó → nós vizinhos |
| `galpao/config/versao` | servidor → todos os nós |

## Testes automáticos

De dentro de `simulador/`:

```bash
uv run python -m unittest discover -s testes          # todos
uv run python -m unittest testes.test_radio -v        # um arquivo, mostrando cada teste
```

Cada arquivo de `testes/` confere o "pronto quando" das tarefas de um nível, por exemplo:
- o rádio perde mais atrás das estantes;
- uma empilhadeira atravessando de B para C não gera "tag sem sinal";
- com o cabo cortado por 60 s, todos os eventos chegam depois, na ordem e sem repetidos.

## Configuração

Todos os números que outra parte do grupo decide estão em `simulador/config.py`, um bloco por
nível:

| Bloco | Exemplos |
|---|---|
| `SENSORES` | erro da medição, taxas, consumo de bateria, tempo de reação |
| `RADIO` | perda, atraso, tentativas, handover |
| `COLISAO` | raio crítico de 2 m, horizonte de 3 s |
| `BORDA` | tempo sem sinal, tempo máximo no confinado, lotação, bateria baixa |
| `SERVIDOR` | banco, permissões |
| `BARRAMENTO` | memória ou MQTT, e os endereços dos brokers |
| `AGENTES` | quantos são, velocidades, frenagem |

Os valores marcados **"Parte 4, provisório"** foram decididos pela dupla do simulador enquanto a
parte responsável não confirma. Para mudar, troca-se só o número; o código não muda.

## Pastas

```
trabalhoRSF/
├── docker/                    nível 7: docker-compose, configuração dos brokers e os dois scripts de teste
├── imagens/                   capturas da tela para este README
└── simulador/
    ├── simulador_2d.py        a janela
    ├── sim.py                 a simulação sem janela (e o modo --mqtt)
    ├── config.py              todos os números ajustáveis
    ├── planta.py  agentes.py  sensores.py  radio.py      níveis 1 a 4
    ├── colisao.py  borda.py  servidor.py                 níveis 5 e 6
    ├── servicos.py            nível 7: o nó e o servidor rodando sozinhos
    ├── metricas.py            nível 8
    ├── tela.py  som.py        o desenho e o som dos alertas
    ├── mapa/                  o galpão feito no Tiled
    ├── cenarios/              os roteiros dos 5 testes
    ├── testes/                testes automáticos, rodar_lote.py e graficos.py
    └── resultados/            CSVs, tabela e gráficos do último lote
```
