#!/usr/bin/env bash
# Tarefa 7.1 · pronto quando: os três brokers sobem, e uma mensagem publicada em A chega a B
# (e a C, passando por B) só nos tópicos da bridge.
#
# Rodar da raiz do repositório:   bash docker/testar_bridges.sh
set -u
cd "$(dirname "$0")"
DC="docker compose -f docker-compose.yml"

echo "== subindo os três brokers"
$DC up -d no-a no-b no-c || exit 1      # só os brokers (os nós da 7.3 ficam fora)
for no in no-a no-b no-c; do                       # espera cada broker aceitar conexões
  for _ in $(seq 20); do
    $DC exec -T $no mosquitto_pub -t ping -m 1 2>/dev/null && break
    sleep 0.5
  done
done
sleep 2                                            # tempo para as bridges conectarem

TMP=$(mktemp -d)
echo "== ouvindo tudo em B e em C por 4 s"
$DC exec -T no-b mosquitto_sub -t 'galpao/#' -v -W 4 > "$TMP/b.txt" 2>/dev/null &
$DC exec -T no-c mosquitto_sub -t 'galpao/#' -v -W 4 > "$TMP/c.txt" 2>/dev/null &
sleep 1

echo "== publicando em A"
pub() { $DC exec -T no-a mosquitto_pub -q 1 -t "$1" -m "$2"; }
pub galpao/A/handover            '{"tag":"emp-01","de":"no-A","para":"no-B"}'
pub galpao/A/heartbeat           '{"no":"no-A"}'
pub galpao/config/versao         '{"versao":2}'
pub galpao/A/tag/ped-01/posicao  '{"id":"ped-01","x":5,"y":12}'
pub galpao/A/evento/invasao      '{"evento":"invasao"}'
wait

falhas=0
confere() {   # confere ARQUIVO TÓPICO DEVE(sim|nao) TEXTO
  if grep -q "^$2 " "$1"; then achou=sim; else achou=nao; fi
  if [ "$achou" = "$3" ]; then echo "  ok     $4"; else echo "  FALHOU $4"; falhas=$((falhas + 1)); fi
}
echo "== resultado"
confere "$TMP/b.txt" galpao/A/handover sim "handover de A chega a B"
confere "$TMP/b.txt" galpao/A/heartbeat sim "heartbeat de A chega a B"
confere "$TMP/b.txt" galpao/config/versao sim "configuração chega a B"
confere "$TMP/c.txt" galpao/config/versao sim "configuração chega a C (passando por B)"
confere "$TMP/b.txt" galpao/A/tag/ped-01/posicao nao "posição de A NÃO sai de A"
confere "$TMP/b.txt" galpao/A/evento/invasao nao "evento de A NÃO sai de A"
for arq in b c; do                                  # nenhuma mensagem pode chegar repetida (laço)
  rep=$(sort "$TMP/$arq.txt" | uniq -d | wc -l)
  if [ "$rep" -eq 0 ]; then echo "  ok     nada repetido em ${arq^^}"; else echo "  FALHOU $rep mensagem(ns) repetida(s) em ${arq^^}"; falhas=$((falhas + 1)); fi
done
rm -rf "$TMP"

if [ $falhas -eq 0 ]; then echo "== 7.1 pronta: tudo certo"; else echo "== $falhas falha(s). Logs: $DC logs"; fi
echo "(os brokers continuam no ar; para descer: $DC down)"
exit $falhas
