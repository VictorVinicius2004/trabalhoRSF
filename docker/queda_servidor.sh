#!/usr/bin/env bash
# Tarefa 7.3 · pronto quando: durante a queda os alertas continuam, e depois dela a fila de cada
# nó esvazia no banco.
#
# Sobe tudo do zero (brokers, três nós e servidor, banco vazio), roda o teste 4 em tempo real
# com o simulador no seu computador e para o servidor de verdade (docker compose stop) dos 5 aos
# 65 s. Leva uns 3 minutos. Rodar da raiz do repositório:
#
#     bash docker/queda_servidor.sh                  (ou: bash docker/queda_servidor.sh outro_cenario)
set -u
cd "$(dirname "$0")"
DC="docker compose -f docker-compose.yml"
CENARIO=${1:-teste4_offline}
CORTA=5; VOLTA=65               # os mesmos do roteiro do teste 4 (cenarios/teste4_offline.py)
SINAL=$(mktemp -u)

echo "== do zero: derrubando o que houver e apagando o banco"
$DC down -v --remove-orphans >/dev/null 2>&1
echo "== construindo a imagem e subindo brokers, nós e servidor"
$DC up -d --build || exit 1
sleep 3                                            # nós e servidor ligam nos brokers

echo "== simulador em tempo real: $CENARIO"
( cd ../simulador && uv run sim.py --mqtt --cenario "$CENARIO" --avisar-inicio "$SINAL" ) &
SIM=$!
while [ ! -e "$SINAL" ]; do sleep 0.1; done        # conta a partir do t = 0 do simulador
rm -f "$SINAL"

sleep $CORTA
echo "== ${CORTA} s: docker compose stop servidor"
$DC stop servidor >/dev/null
sleep $((VOLTA - CORTA))
echo "== ${VOLTA} s: docker compose start servidor"
$DC start servidor >/dev/null
wait $SIM
sleep 3                                            # a fila termina de esvaziar

echo
echo "== o que cada nó gerou e a fila no fim"
falhas=0
declare -A gerou
for s in a b c; do
  linha=$($DC logs --no-log-prefix borda-$s 2>/dev/null | grep "· fila" | tail -1)
  echo "  borda-$s: ${linha:-nenhum evento}"
  fila=$(echo "$linha" | grep -o "fila [0-9]*" | grep -o "[0-9]*")
  g=$(echo "$linha" | grep -o "gerou [0-9]*" | grep -o "[0-9]*")
  gerou[no-${s^^}]=${g:-0}
  if [ "${fila:-0}" != "0" ]; then echo "  FALHOU: a fila do no-${s^^} não esvaziou"; falhas=$((falhas + 1)); fi
done

echo "== o que está no banco"
resumo=$($DC exec -T servidor uv run --no-sync servidor.py --resumo)
echo "$resumo" | grep -v -e "^banco " -e "^tipos "
for no in no-A no-B no-C; do
  nb=$(echo "$resumo" | grep "^banco $no " | awk '{print $3}')
  if [ "${nb:-0}" = "${gerou[$no]}" ]; then
    echo "  ok     $no: ${gerou[$no]} gerados, ${nb:-0} no banco"
  else
    echo "  FALHOU $no: ${gerou[$no]} gerados, ${nb:-0} no banco"; falhas=$((falhas + 1))
  fi
done

# a mesma rodada em memória (sem containers) tem de gerar os mesmos tipos de evento; se um nó
# ficou surdo, aparece aqui (ex. sem_sinal no lugar de uma colisão)
esperado=$(cd ../simulador && uv run python -c "
from sim import Simulacao, carregar_cenario, duracao_cenario
s = Simulacao(roteiro=carregar_cenario('$CENARIO')); s.rodar(duracao_cenario('$CENARIO'))
print(' '.join(sorted(e['evento'] for e in s.servidor.eventos)))")
obtido=$(echo "$resumo" | grep "^tipos " | cut -d' ' -f2-)
if [ "$esperado" = "$obtido" ]; then
  echo "  ok     mesmos eventos da simulação em memória: $esperado"
else
  echo "  FALHOU eventos diferentes da simulação em memória"
  echo "         memória:    $esperado"
  echo "         containers: $obtido"
  falhas=$((falhas + 1))
fi

if [ $falhas -eq 0 ]; then echo "== 7.3 pronta: alertas acima com (servidor fora), e as filas esvaziaram no banco"
else echo "== $falhas falha(s). Logs: $DC logs servidor borda-a borda-b borda-c"; fi
echo "(tudo continua no ar; para descer: $DC down -v)"
exit $falhas
