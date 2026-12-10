# Simulador de alertas de colisão em galpões

Um simulador 2D de um galpão logístico em que pedestres e empilhadeiras dividem os mesmos
corredores. Cada pessoa e cada empilhadeira leva uma tag de localização sem fio, e um sistema
de alerta usa essas posições para avisar os dois lados quando uma colisão está para acontecer.

O simulador reproduz o caminho inteiro de um aviso, não só o resultado. Uma tag mede a posição
com erro e transmite por um rádio que perde mensagens atrás das estantes. O nó de borda da área
decide se há risco, e o alerta volta pela rede até a tag certa. Por isso dá para perguntar
coisas como "o alerta chega a tempo se o rádio perder 30% das mensagens?" e responder com
números.

![Cruzamento sem visão: a empilhadeira freia e o pedestre recebe o alerta](imagens/tela_cruzamento.png)

*A empilhadeira e o pedestre não se veem por causa das estantes. O sistema prevê a colisão, a
empilhadeira freia e a tag do pedestre recebe o alerta, mesmo com o servidor fora do ar.*

## O que ele simula

- **Pessoas e empilhadeiras com rotina.** Elas andam pelo galpão com tarefas próprias, como
  buscar paletes nas estantes, ir às docas ou à conferência. Seguem rotas pelos corredores,
  freiam e reagem ao que conseguem ver.
- **Tags com erro de medição.** A posição medida tem erro de cerca de 15 cm. A tag transmite 10
  vezes por segundo perto de risco e 1 vez por segundo longe dele, gasta bateria e tem um botão
  de emergência (SOS).
- **Um rádio realista.** O sinal enfraquece com a distância e com cada estante no caminho. As
  mensagens chegam com atraso, e alertas e SOS são reenviados quando se perdem. Cada tag fala
  com o nó da sua área e troca de nó ao mudar de área.
- **Previsão de colisão.** O sistema estima a velocidade de cada um e prevê onde estarão nos
  próximos 3 segundos. Se uma empilhadeira e um pedestre vão ficar perto demais, os dois são
  avisados. Uma proteção contra o ruído da medição evita alarmes falsos de quem só anda lado a
  lado.
- **Regras de segurança do galpão.** O sistema também cobre:
  - zona restrita: só entra quem tem permissão;
  - espaço confinado: tempo máximo e lotação;
  - SOS;
  - tag sem sinal e bateria baixa.
- **Nós de borda e servidor.** Os alertas são decididos perto das tags, sem depender do servidor.
  O servidor guarda os eventos num banco SQLite e distribui a configuração. Se ele cair, cada nó
  guarda os eventos numa fila e entrega tudo quando ele voltar, sem repetir.
- **MQTT de verdade, se quiser.** O mesmo sistema pode rodar com brokers Mosquitto, com cada nó
  e o servidor num container Docker separado.

## Como rodar

Você precisa de Python 3.12 ou mais novo e do [uv](https://docs.astral.sh/uv/). O Docker só é
necessário para o modo MQTT.

```bash
git clone https://github.com/VictorVinicius2004/trabalhoRSF.git
cd trabalhoRSF/simulador
uv sync                      # instala as dependências
uv run simulador_2d.py       # abre o galpão num turno normal, com tarefas sorteadas
```

Para ver uma situação específica, escolha um cenário de `cenarios/`:

```bash
uv run simulador_2d.py --cenario teste1_cruzamento                 # cruzamento sem visão
uv run simulador_2d.py --cenario teste1_cruzamento --sem-sistema   # o mesmo, sem alertas: a colisão acontece
uv run simulador_2d.py --cenario teste3_nr33                       # zona restrita, espaço confinado e SOS
uv run simulador_2d.py --cenario teste4_offline --velocidade 4     # servidor fora do ar por 60 s
```

### Opções

| Opção | O que faz |
|---|---|
| `--cenario NOME` | usa um roteiro fixo de `cenarios/`; sem ela, as tarefas são sorteadas |
| `--semente N` | troca o sorteio; a mesma semente sempre dá a mesma simulação (padrão: 42) |
| `--velocidade V` | velocidade inicial: 1, 2, 4 ou 8 vezes o tempo real |
| `--sem-sistema` | tudo funciona, mas nenhum alerta chega a ninguém; serve para comparar |
| `--perda-extra P` | o rádio perde uma fração a mais das mensagens, por exemplo `0.3` = 30% |
| `--sem-som` | desliga o som dos alertas |
| `--segundos N` | para depois de N segundos simulados |
| `--gravar PASTA` | não abre a janela; salva uma imagem a cada 0,5 s simulado, para montar um vídeo |

### Teclas

| Tecla | O que faz |
|---|---|
| `espaço` | pausa e continua |
| `1` `2` `4` `8` | velocidade |
| clique | escolhe um pedestre |
| `S` | aperta o SOS do pedestre escolhido |
| `P` | dá ou tira a permissão do pedestre escolhido para a zona restrita |
| `D` | derruba e religa o servidor |
| `R` | mostra o rádio: com qual nó cada tag fala, e as mensagens perdidas |
| `L` | alterna entre o painel do servidor e a legenda |
| `C` | mostra as rotas planejadas |
| `M` | liga e desliga o som |
| `ESC` | sai |

### O que aparece na tela

O galpão é dividido em três áreas, cada uma com um nó de borda:

- **A:** recebimento, com as docas;
- **B:** estoque, com os corredores de estantes;
- **C:** a zona restrita e o espaço confinado.

Quem recebe um alerta ganha um anel vermelho e o motivo escrito embaixo. O painel da direita
mostra cada pessoa e empilhadeira com velocidade e estado. Mostra também os nós, com quantos
eventos cada um tem esperando o servidor, e os últimos eventos gravados no banco.

![Invasão da zona restrita, com o rádio à mostra](imagens/tela_invasao_radio.png)

*Com a tecla `R`, as linhas tracejadas mostram com qual nó cada tag está falando. Aqui, uma
pessoa sem permissão entrou na zona restrita e o nó da área C disparou o alerta de invasão.*

### Sem janela

A mesma simulação roda sem interface, com o mesmo resultado para a mesma semente. No fim, ela
mostra onde cada um terminou e as medições da rodada.

```bash
uv run sim.py --cenario teste1_cruzamento
```

## Cenários e resultados

Os cenários de `cenarios/` são situações de risco com roteiro fixo. Para medir se o sistema
funciona, cada um roda 50 vezes, com sementes diferentes. A semente muda o erro de medição e o
que o rádio perde.

| Cenário | Situação | O sistema passa quando | Resultado (50 rodadas) |
|---|---|---|---|
| `teste1_cruzamento` | uma empilhadeira e um pedestre chegam ao mesmo cruzamento sem se ver | o alerta chega em menos de 1 s e ninguém colide | 49 passaram e nenhuma colisão. Sem o sistema, 50 colisões |
| `teste2_paralelo` | os dois andam lado a lado, a 2,75 m, sem risco real | no máximo 5% de alarmes falsos | 50 passaram, nenhum alarme falso |
| `teste3_nr33` | uma pessoa invade a zona restrita; outra passa do tempo no espaço confinado e aperta SOS | cada ocorrência gravada no banco em menos de 1 s | 50 passaram |
| `teste4_offline` | os cenários 1 e 3 juntos, com o servidor fora do ar por 60 s | nenhum alerta perdido e todos os eventos no banco depois, sem repetição | 50 passaram |
| `teste5_perda` | o cruzamento do cenário 1 com o rádio perdendo 0, 10, 30 e 50% das mensagens | pelo menos 95% das rodadas sem colisão | 50, 50, 50 e 48 passaram: ainda protege com 50% de perda |

Para rodar tudo de novo e refazer a tabela e os gráficos de `resultados/`:

```bash
uv run testes/rodar_lote.py                          # todos os cenários, usando todos os núcleos do processador
uv run testes/rodar_lote.py teste1 --sementes 5      # um cenário só, com menos rodadas
uv run testes/rodar_lote.py teste1 --sem-sistema     # o mesmo cenário, sem alertas, para comparar
uv run testes/graficos.py                            # gera resultados/tabela.csv e os gráficos
```

Cada rodada vira uma linha em `resultados/<cenário>.csv`, com estas colunas:

| Coluna | O que mede |
|---|---|
| `alertou` | houve alerta na rodada |
| `atraso_alerta_s` | quanto tempo o alerta levou para chegar desde que o risco surgiu |
| `menor_dist_real_m` | a menor distância real entre a empilhadeira e o pedestre |
| `colisao` | houve colisão (o pedestre encostou na empilhadeira) |
| `falsos_alarmes` | alertas sem risco real |
| `pacotes_perdidos` | mensagens que o rádio não entregou |
| `eventos_gerados`, `eventos_no_banco` | eventos criados pelos nós e quantos chegaram ao banco |

Para criar um cenário novo, crie um arquivo em `cenarios/` com um dicionário `ROTEIRO`. Use
`teste3_nr33.py` como modelo. Cada pessoa ou empilhadeira tem:
- ponto de partida: um lugar do mapa ou coordenadas;
- tarefas: aonde ir e quanto tempo ficar.

Também dá para marcar acontecimentos com hora, por exemplo
`(130.0, "sos", "ped-03")` ou `(5.0, "corta", "servidor")`. Depois é só rodar:

```bash
uv run simulador_2d.py --cenario meu_cenario
```

## Modo MQTT com Docker

Por padrão, os nós e o servidor trocam mensagens em memória, dentro do próprio simulador. No
modo MQTT, o mesmo código roda sobre brokers Mosquitto de verdade, cada nó e o servidor no seu
próprio container. As regras de alerta são as mesmas nos dois modos.

- **Um broker por área.** Os brokers ficam ligados em linha (A–B–C), como as áreas do galpão.
- **O que circula entre áreas:** só os avisos de troca de área, os sinais de que o nó está vivo
  e a configuração.
- **O que fica na área:** as posições e os eventos.

Os comandos abaixo rodam a partir da raiz do repositório, com o Docker instalado:

```bash
bash docker/testar_bridges.sh      # sobe os 3 brokers e confere o que passa de uma área para outra
bash docker/queda_servidor.sh      # roda o cenário com servidor fora, parando o container do servidor por 60 s
docker compose -f docker/docker-compose.yml down -v      # desce tudo e apaga o banco
```

O `queda_servidor.sh` leva uns 3 minutos e roda em tempo real. Ele mostra cada alerta que chega
enquanto o servidor está parado. No fim, confere três coisas:
- a fila de cada nó esvaziou;
- tudo o que os nós geraram está no banco;
- o resultado é igual ao da mesma simulação em memória.

Para usar o MQTT no seu próprio código, troque `"tipo": "memoria"` por `"tipo": "mqtt"` no bloco
`BARRAMENTO` do `config.py`, ou rode com `RSF_BARRAMENTO=mqtt`.

## Testes automáticos

De dentro de `simulador/`:

```bash
uv run python -m unittest discover -s testes        # todos
uv run python -m unittest testes.test_radio -v      # um arquivo, mostrando cada teste
```

Alguns exemplos do que é conferido:
- o rádio perde mais mensagens atrás das estantes;
- uma empilhadeira que muda de área não é dada como "sem sinal";
- com o servidor fora por 60 s, todos os eventos chegam depois, na ordem e sem repetição.

## Configuração

Os números ajustáveis estão em `simulador/config.py`, separados por assunto. Mudar um valor ali
não exige mexer em nenhum outro arquivo.

| Bloco | Exemplos |
|---|---|
| `SENSORES` | erro da medição, frequência de envio, consumo de bateria, tempo de reação das pessoas |
| `RADIO` | perda pela distância e pelas estantes, atraso, reenvios, troca de área |
| `COLISAO` | distância considerada perigosa (2 m) e quanto tempo à frente prever (3 s) |
| `BORDA` | quando uma tag conta como sem sinal, tempo máximo e lotação no espaço confinado, bateria baixa |
| `SERVIDOR` | arquivo do banco e quem pode entrar na zona restrita |
| `BARRAMENTO` | memória ou MQTT, e o endereço dos brokers |
| `AGENTES` | quantas pessoas e empilhadeiras, velocidades e frenagem |

O galpão em si (paredes, estantes, áreas, zonas e pontos de trabalho) é desenhado no editor
[Tiled](https://www.mapeditor.org/), em `mapa/galpao.tmj`. Mudar o desenho muda a simulação.

## Como o código é organizado

O simulador é montado em camadas. Cada camada só usa a de baixo, e todas avançam juntas em
passos de 0,1 s. Só as pessoas, as tags, a tela e as medições conhecem a posição real de cada
um. O rádio e o sistema de alerta trabalham com a posição medida, com erro, como num galpão de
verdade.

| Camada | Arquivo | Papel |
|---|---|---|
| Galpão | `planta.py` | lê o mapa e calcula rotas pelos corredores |
| Pessoas e empilhadeiras | `agentes.py` | andam, freiam e reagem ao que veem |
| Tags | `sensores.py` | medem a posição, transmitem, gastam bateria e executam o alerta |
| Rádio | `radio.py` | entrega, atrasa ou perde cada mensagem |
| Previsão de colisão | `colisao.py` | estima velocidades e avisa quem está em risco |
| Nós de borda | `borda.py` | regras das zonas, SOS, falhas, fila offline e transporte (memória ou MQTT) |
| Servidor | `servidor.py` | banco de eventos e configuração |
| Modo container | `servicos.py` | roda um nó ou o servidor sozinho, ligado aos brokers |
| Medições | `metricas.py` | mede cada rodada: atraso do alerta, distâncias, colisões, perdas |
| Tela e som | `tela.py`, `som.py`, `simulador_2d.py` | desenham e tocam o que acontece; não decidem nada |

```
trabalhoRSF/
├── docker/              brokers Mosquitto, imagem dos containers e os scripts do modo MQTT
├── imagens/             capturas de tela deste README
└── simulador/
    ├── simulador_2d.py  a janela
    ├── sim.py           a simulação sem janela
    ├── config.py        os números ajustáveis
    ├── mapa/            o galpão (Tiled)
    ├── cenarios/        os roteiros fixos
    ├── testes/          testes automáticos e os scripts de lote e gráficos
    └── resultados/      tabelas e gráficos da última bateria de rodadas
```
