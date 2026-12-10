"""O maestro: monta todos os níveis e roda o laço, um passo de 0,1 s por vez.

Só este arquivo conhece todos os níveis. Um nível nunca chama outro: o sim.py entrega a saída
de um como entrada do próximo, sempre pelo contrato. A janela (simulador_2d.py) e os testes usam
esta mesma classe, então a janela mostra exatamente o que os testes medem.

Um passo, na ordem (entre parênteses, o nível):
    agentes andam (2)           agente.passo(dt)
    tags medem (3)              sensores.medir(mundo, t)          -> mensagens C3
    rádio entrega (4)           radio.entregar(msgs, t)           -> mensagens que chegaram, com destino
    decisores decidem (5)       colisao.decidir / no.processar    -> alertas C4 e eventos C5
    servidor grava (6)          servidor.gravar(evento)
    rádio entrega (4)           radio.entregar(alertas, t)        -> alertas que chegaram ao alvo
    atuadores agem (3)          sensores.atuar(mundo, alertas)
    métricas observam (8)       metricas.observar(...)

Rodar sem janela:
    uv run sim.py --semente 3 --segundos 60
    uv run sim.py --cenario cruzamento_cego --segundos 30     (roteiro fixo de cenarios/)
"""
import argparse
import hashlib
import importlib
import random

from agentes import criar_agentes, criar_agentes_roteiro
from borda import NoBorda, novo_barramento
from colisao import Colisao
from config import AGENTES, BARRAMENTO, BORDA, COLISAO, CONFIG, METRICAS, RADIO, SENSORES, SERVIDOR
from metricas import Metricas
from planta import Planta
from radio import Radio
from sensores import Sensores
from servidor import Servidor


class Simulacao:
    def __init__(self, semente=CONFIG["semente"], roteiro=None, sistema=True, perda_extra=None,
                 mqtt=False):
        """roteiro: dicionário ROTEIRO de um arquivo de cenarios/ (veja carregar_cenario).
        Sem ele, usa as tarefas sorteadas de config.AGENTES.
        sistema=False: a rede funciona, mas nenhum alerta chega aos atuadores (8.2). É o
        "sem o sistema" dos testes: mostra que o cenário é perigoso de verdade.
        perda_extra: troca a perda extra do rádio (4.5) nesta execução; é o que as VARIACOES
        do teste 5 mudam.
        mqtt=True (7.3): os nós e o servidor não rodam aqui; são os containers do docker/, e o
        simulador só publica as tags nos brokers e recebe os alertas de volta."""
        self.semente = semente
        self.dt = CONFIG["dt"]
        self.t, self.passos = 0.0, 0
        self.planta = Planta()
        if roteiro is None:
            self.mundo = criar_agentes(self.planta, AGENTES, semente)
        else:
            self.mundo = criar_agentes_roteiro(self.planta, roteiro, AGENTES, semente)
        # eventos com hora marcada, ex. (30.0, "sos", "ped-03"); quem os usa são a 3.4 e a 4.5
        self.eventos_roteiro = sorted((roteiro or {}).get("eventos", []))
        # cada nível tem o próprio sorteio: mexer no rádio não muda o caminho das pessoas
        self.sensores = Sensores(SENSORES, self._sorteio("sensores"))
        self.radio = Radio(self.planta, {**RADIO, "dt": self.dt}, self._sorteio("radio"))
        if perda_extra is not None:
            self.radio.perda_extra = perda_extra
        self.colisao = Colisao(COLISAO)
        self._colisoes = 0                     # quantos eventos de colisão já foram para os nós
        self.remoto = None
        if mqtt:                               # 7.3: nós e servidor nos containers
            from servicos import NoRemoto, Remoto, SemServidor
            self.remoto = Remoto(self.planta)
            # as métricas só precisam do id dos nós; eventos e banco ficam nos containers
            self.nos = [NoRemoto(n["id"]) for n in self.planta.nos()]
            self._no_por_id, self.servidor = {}, SemServidor()
        else:
            cfg = {k: v for k, v in BARRAMENTO.items() if k != "brokers"}
            self.barramento = novo_barramento(**cfg)        # C7: em memória ou MQTT (7.2)
            self.nos = [NoBorda(n, self.planta, BORDA, self.barramento) for n in self.planta.nos()]
            self._no_por_id = {no.id: no for no in self.nos}
            self.servidor = Servidor(SERVIDOR, self.barramento)
            self.servidor.enviar_config("inicio", 0.0)    # 6.2: a configuração inicial vai aos nós
        self.metricas = Metricas(METRICAS)
        self.sistema = sistema
        self.alertas = []                      # alertas do último passo (a tela pode ler)

    def _sorteio(self, nivel):
        return random.Random(f"{self.semente}/{nivel}")

    def _eventos(self):
        """Eventos do roteiro com hora marcada que já chegaram, ex. (30.0, "sos", "ped-03")."""
        while self.eventos_roteiro and self.eventos_roteiro[0][0] <= self.t + 1e-9:
            _, tipo, alvo = self.eventos_roteiro.pop(0)
            if tipo == "sos":
                self.sensores.apertar_sos(alvo)
            elif self.remoto and alvo == "servidor":    # 7.3: quem derruba é o docker/queda_servidor.sh
                continue
            elif tipo == "corta":                       # alvo: id de um nó ou "servidor"
                self.radio.cortar(alvo)
            elif tipo == "religa":
                self.radio.religar(alvo)

    def passo(self):
        dt, t = self.dt, self.t
        self._eventos()
        for ag in self.mundo:
            ag.passo(dt)
        msgs = self.sensores.medir(self.mundo, t)
        entregues = self.radio.entregar(msgs, t)
        chegaram = [m for m in entregues if m.get("tipo") != "alerta"]   # cada uma com "destino"
        alertas = self.colisao.decidir(chegaram, t)
        # 5.1: cada colisão evitada vai, só para registro, ao nó que a empilhadeira está usando
        for ev in self.colisao.eventos[self._colisoes:]:
            if self.remoto:
                self.remoto.colisao(self.radio.no_de.get(ev["origem"]), ev)
                continue
            no = self._no_por_id.get(self.radio.no_de.get(ev["origem"]))
            if no is not None:
                no.registrar_colisao(ev)
        self._colisoes = len(self.colisao.eventos)
        if self.remoto:                                 # 7.3: as regras rodam nos containers
            alertas += self.remoto.passo(chegaram, t)
        for no in ([] if self.remoto else self.nos):
            a, eventos = no.processar(chegaram, t)
            alertas += a
            for ev in eventos:
                # com o cabo cortado (4.5) o evento não chega ao servidor; quem guarda e reenvia
                # é a fila offline do nó (5.5), avisada pelo confirmar(evento, gravou), se existir
                gravou = self.radio.ligado(no.id) and self.servidor.gravar(ev)
                if hasattr(no, "confirmar"):
                    no.confirmar(ev, bool(gravou))
            if self.radio.ligado(no.id):                # 6.3: o nó está vivo; 6.1: amostras
                self.servidor.batimento(no.id, len(no.fila), no.amostras, t)
                no.amostras = []
        # os alertas também passam pelo rádio até o atuador (chega só o que o rádio entrega)
        entregues += self.radio.entregar(alertas, t)
        recebidos = [m for m in entregues if m.get("tipo") == "alerta"] if self.sistema else []
        self.sensores.atuar(self.mundo, recebidos)
        self.alertas = recebidos
        self.metricas.observar(self, msgs, chegaram, alertas)
        self.passos += 1
        self.t = self.passos * dt

    def rodar(self, segundos):
        while self.t < segundos - 1e-9:
            self.passo()

    def assinatura(self):
        """Resumo curto do estado de todos os agentes. Mesma semente e mesmo tempo dão a mesma
        assinatura, com ou sem janela."""
        s = ";".join(f"{a.id}:{a.x:.6f},{a.y:.6f},{a.vel:.6f},{a.estado}" for a in self.mundo)
        return hashlib.sha1(s.encode()).hexdigest()[:12]


def carregar_cenario(nome):
    """O ROTEIRO de cenarios/<nome>.py."""
    return importlib.import_module(f"cenarios.{nome}").ROTEIRO


def duracao_cenario(nome, padrao=60.0):
    """O DURACAO_S de cenarios/<nome>.py, se houver."""
    return getattr(importlib.import_module(f"cenarios.{nome}"), "DURACAO_S", padrao)


def rodar_tempo_real(sim, segundos, roteiro, avisar=None):
    """7.3: um segundo de simulação por segundo de relógio, para a queda do servidor (60 s de
    verdade) cair na hora certa. Mostra cada alerta que volta dos nós."""
    import time
    marcas = {tipo: t for t, tipo, alvo in (roteiro or {}).get("eventos", []) if alvo == "servidor"}
    queda = (marcas.get("corta"), marcas.get("religa"))
    if queda[0] is not None:
        print(f"servidor fora dos {queda[0]:.0f} aos {queda[1]:.0f} s (docker/queda_servidor.sh)")
    ligados, durante = set(), 0
    inicio = time.monotonic()
    if avisar:
        open(avisar, "w").close()
    while sim.t < segundos - 1e-9:
        sim.passo()
        for al in sim.alertas:
            chave = (al["alvo"], al["motivo"], al["origem"])
            if al["estado"] == "ligado" and chave not in ligados:
                ligados.add(chave)
                fora = queda[0] is not None and queda[0] <= sim.t <= queda[1]
                durante += fora
                print(f"{sim.t:6.1f} s  alerta {al['motivo']:<16} {al['alvo']:<7} de {al['origem']}"
                      + ("   (servidor fora)" if fora else ""), flush=True)
            elif al["estado"] == "desligado":
                ligados.discard(chave)
        espera = inicio + sim.t - time.monotonic()
        if espera > 0:
            time.sleep(espera)
    if queda[0] is not None:
        print(f"alertas que chegaram com o servidor fora: {durante}")


def main():
    ap = argparse.ArgumentParser(description="Roda a simulação sem janela.")
    ap.add_argument("--semente", type=int, default=CONFIG["semente"])
    ap.add_argument("--segundos", type=float, help="padrão: DURACAO_S do cenário, ou 60")
    ap.add_argument("--cenario", help="roteiro fixo de cenarios/, ex. cruzamento_cego")
    ap.add_argument("--sem-sistema", action="store_true", help="nenhum alerta chega aos atuadores")
    ap.add_argument("--perda-extra", type=float, help="perda extra do rádio, ex. 0.3 (teste 5)")
    ap.add_argument("--mqtt", action="store_true",
                    help="7.3: nós e servidor nos containers do docker/; roda em tempo real (1x)")
    ap.add_argument("--avisar-inicio", help="7.3: cria este arquivo quando o t = 0 começa")
    a = ap.parse_args()
    roteiro = carregar_cenario(a.cenario) if a.cenario else None
    sim = Simulacao(a.semente, roteiro, sistema=not a.sem_sistema, perda_extra=a.perda_extra,
                    mqtt=a.mqtt)
    segundos = a.segundos or (duracao_cenario(a.cenario) if a.cenario else 60.0)
    if a.mqtt:
        rodar_tempo_real(sim, segundos, roteiro, a.avisar_inicio)
    else:
        sim.rodar(segundos)
    print(f"semente {a.semente} · {sim.t:.1f} s · {sim.passos} passos · assinatura {sim.assinatura()}")
    for ag in sim.mundo:
        print(f"  {ag.id}  ({ag.x:5.1f}, {ag.y:5.1f})  {ag.vel:3.1f} m/s  {ag.estado}")
    print("  métricas:", sim.metricas.linha())


if __name__ == "__main__":
    main()
