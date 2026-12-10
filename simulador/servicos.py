"""Nível 7.3 — o nó e o servidor como programas de verdade, cada um no seu container.

    uv run borda.py --area A        nó da área A, ligado ao broker da área (RSF_MQTT_HOST)
    uv run servidor.py              servidor, ligado aos três brokers (RSF_BROKERS)
    uv run servidor.py --resumo     o que está no banco (para conferir depois da queda)
    uv run sim.py --mqtt --cenario teste4_offline
                                    o simulador publica as tags nos brokers, em tempo real

O código das regras é o mesmo da simulação em memória (NoBorda, Servidor); aqui só muda quem
chama. Tópicos novos, todos dentro da área (não passam pela bridge, exceto o heartbeat):
    galpao/<area>/relogio      sim -> nó        {"t"}: hora da simulação, a cada passo
    galpao/<area>/colisao      sim -> nó        colisão evitada pela empilhadeira (5.1)
    galpao/<area>/alerta       nó -> sim        {"alertas": [C4, ...]}
    galpao/<area>/confirmado   servidor -> nó   {"id_evento"}: gravou, pode tirar da fila
    galpao/<area>/heartbeat    nó -> servidor   {"no", "fila", "gerou", "amostras", "t"}, a cada 1 s
"""
import argparse
import os
import sqlite3
import sys
import time
from collections import defaultdict

from borda import BarramentoMQTT, NoBorda
from config import BARRAMENTO, BORDA, SERVIDOR
from planta import Planta
from servidor import Servidor

REENVIO_S = 1.0         # 5.5: evento sem confirmação é reenviado a cada 1 s (de simulação)
BATIMENTO_S = 1.0       # 6.3: o nó avisa o servidor que está vivo
CONFIG_S = 10.0         # 6.2: o servidor repete a configuração (quem ligou depois também recebe)


def log(*partes):
    print(*partes, flush=True)


def brokers():
    """{"A": ("localhost", 1883), ...}. RSF_BROKERS="A=no-a:1883,B=no-b:1883" vale mais."""
    texto = os.environ.get("RSF_BROKERS")
    if texto:
        pares = dict(p.split("=") for p in texto.split(","))
    else:
        pares = BARRAMENTO["brokers"]
    return {area: (end.split(":")[0], int(end.split(":")[1])) for area, end in pares.items()}


def conectar(host, porta, quem):
    """Tenta até o broker aceitar (no container, o broker pode subir depois)."""
    while True:
        try:
            bus = BarramentoMQTT(host, porta)
            log(f"{quem}: ligado ao broker {host}:{porta}")
            return bus
        except (ConnectionError, OSError, TimeoutError) as e:
            log(f"{quem}: broker {host}:{porta} ainda fora ({e.__class__.__name__}), tentando de novo")
            time.sleep(1)


# ---------------------------------------------------------------- nó de borda
class ServicoNo:
    """Um NoBorda que recebe tudo pelo broker e anda no relógio que o simulador publica."""

    def __init__(self, area, bus):
        self.area, self.bus = area, bus
        self.planta = Planta()
        self.info = next(n for n in self.planta.nos() if n["area"] == area)
        self.novo()

    def novo(self):
        """Estado zerado. Também usado quando o relógio volta para trás (rodada nova)."""
        self.bus.assinaturas = []
        self.no = NoBorda(self.info, self.planta, BORDA, self.bus)
        a = self.area
        self.bus.assinar(f"galpao/{a}/relogio", lambda _, m: setattr(self, "relogio", m["t"]))
        self.bus.assinar(f"galpao/{a}/colisao", lambda _, ev: self.no.registrar_colisao(ev))
        self.bus.assinar(f"galpao/{a}/confirmado", self.confirmado)
        self.relogio, self.feito = None, None
        self.enviado = {}               # id_evento -> hora do último envio ao servidor
        self.ultimo_batimento = -1e9
        self.fila_vista = 0

    def confirmado(self, _topico, m):
        for ev in list(self.no.fila):
            if ev["id_evento"] == m["id_evento"]:
                self.no.confirmar(ev, True)
                self.enviado.pop(ev["id_evento"], None)

    def rodar(self):
        log(f"nó {self.info['id']}: esperando o simulador")
        while True:
            self.bus.receber(1.0)
            t = self.relogio
            if t is None or t == self.feito:
                continue
            if self.feito is not None and t < self.feito - 1.0:
                log(f"nó {self.info['id']}: o relógio voltou para {t:.1f} s, rodada nova")
                self.novo()
                self.relogio = t
            self.passo(t)

    def passo(self, t):
        no, a = self.no, self.area
        self.feito = no.t = t
        alertas = no.regras()                          # as mesmas regras da simulação em memória
        if alertas:
            self.bus.publicar(f"galpao/{a}/alerta", {"alertas": alertas})
        for ev in no.fila:                             # 5.5: reenvia o que o servidor não confirmou
            ultimo = self.enviado.setdefault(ev["id_evento"], t)   # o 1º envio foi no evento()
            if t - ultimo >= REENVIO_S - 1e-9:
                self.bus.publicar(f"galpao/{a}/evento/{ev['evento']}", ev)
                self.enviado[ev["id_evento"]] = t
        if t - self.ultimo_batimento >= BATIMENTO_S - 1e-9:
            self.bus.publicar(f"galpao/{a}/heartbeat", {"no": no.id, "fila": len(no.fila),
                                                       "gerou": no.contador, "amostras": no.amostras,
                                                       "t": t})
            no.amostras = []
            self.ultimo_batimento = t
        if len(no.fila) != self.fila_vista:
            self.fila_vista = len(no.fila)
            log(f"nó {no.id}: t={t:6.1f} s · fila {len(no.fila)} · gerou {no.contador}")


def main_no():
    ap = argparse.ArgumentParser(description="Nó de borda sozinho, ligado a um broker MQTT (7.3).")
    ap.add_argument("--area", required=True, choices=["A", "B", "C"])
    ap.add_argument("--host", default=os.environ.get("RSF_MQTT_HOST"))
    ap.add_argument("--porta", type=int, default=int(os.environ.get("RSF_MQTT_PORTA", 0)) or None)
    a = ap.parse_args()
    host, porta = brokers()[a.area]
    bus = conectar(a.host or host, a.porta or porta, f"nó {a.area}")
    ServicoNo(a.area, bus).rodar()


# ---------------------------------------------------------------- servidor
class ServicoServidor:
    def __init__(self, banco, enderecos):
        os.makedirs(os.path.dirname(banco) or ".", exist_ok=True)
        self.servidor = Servidor({**SERVIDOR, "banco": banco})
        s = self.servidor
        s.versao = s.db.execute("SELECT COALESCE(MAX(versao), 0) FROM auditoria_config").fetchone()[0]
        self.gerou = {}                                # nó -> eventos que ele diz ter gerado
        self.buses = {}
        for area, (host, porta) in enderecos.items():
            bus = self.buses[area] = conectar(host, porta, f"servidor (área {area})")
            bus.assinar(f"galpao/{area}/evento/+", lambda _, ev, bus=bus, area=area:
                        self.evento(bus, area, ev))
            bus.assinar(f"galpao/{area}/heartbeat", self.batimento)
        s.barramento = next(iter(self.buses.values()))  # a configuração sai por um broker e
        n = len(s.eventos)                              # a bridge leva aos outros
        log(f"servidor: no ar · banco {banco} com {n} eventos")
        self.config = s.enviar_config("inicio", 0.0)

    def evento(self, bus, area, ev):
        s = self.servidor
        novo = s.db.execute("SELECT 1 FROM eventos WHERE id_evento = ?",
                            (ev["id_evento"],)).fetchone() is None
        if s.gravar(ev):
            bus.publicar(f"galpao/{area}/confirmado", {"id_evento": ev["id_evento"]})
            if novo:
                log(f"servidor: gravou {ev['id_evento']} {ev['evento']} (t={ev['ts']:.1f} s)")

    def batimento(self, _topico, b):
        self.servidor.batimento(b["no"], b["fila"], [tuple(x) for x in b["amostras"]], b["t"])
        self.gerou[b["no"]] = b["gerou"]

    def rodar(self):
        ultimo_config = ultimo_log = time.monotonic()
        while True:
            for bus in self.buses.values():
                bus.receber(0.05)
            agora = time.monotonic()
            if agora - ultimo_config >= CONFIG_S:
                self.servidor.barramento.publicar("galpao/config/versao", self.config)
                ultimo_config = agora
            if agora - ultimo_log >= 5.0 and self.servidor.nos:
                filas = ", ".join(f"{no} fila {b['fila']}" for no, b in sorted(self.servidor.nos.items()))
                log(f"servidor: banco {len(self.servidor.eventos)} eventos · {filas}")
                ultimo_log = agora


def resumo(banco):
    """Conta o que está no banco, por tipo e por nó (o id_evento começa com o id do nó)."""
    db = sqlite3.connect(banco)
    linhas = db.execute("SELECT id_evento, evento FROM eventos ORDER BY rowid").fetchall()
    por_no, por_tipo = defaultdict(int), defaultdict(int)
    for id_ev, tipo in linhas:
        por_no[id_ev.rsplit("-", 1)[0]] += 1
        por_tipo[tipo] += 1
    print(f"eventos no banco: {len(linhas)}")
    print("  por nó:   " + ", ".join(f"{k} {v}" for k, v in sorted(por_no.items())))
    print("  por tipo: " + ", ".join(f"{k} {v}" for k, v in sorted(por_tipo.items())))
    for no, n in sorted(por_no.items()):
        print(f"banco {no} {n}")                      # linhas para o script conferir
    print("tipos " + " ".join(sorted(tipo for _, tipo in linhas)))


def main_servidor():
    ap = argparse.ArgumentParser(description="Servidor sozinho, ligado aos brokers MQTT (7.3).")
    ap.add_argument("--banco", default=os.environ.get("RSF_BANCO", "resultados/servidor.db"))
    ap.add_argument("--resumo", action="store_true", help="só mostra o que está no banco e sai")
    a = ap.parse_args()
    if a.resumo:
        resumo(a.banco)
        return
    ServicoServidor(a.banco, brokers()).rodar()


# ---------------------------------------------------------------- lado do simulador
class Remoto:
    """O que o sim.py usa no modo --mqtt no lugar dos nós e do servidor em memória."""

    def __init__(self, planta):
        self.area_do_no = {n["id"]: n["area"] for n in planta.nos()}
        self.buses = {area: conectar(h, p, f"simulador (área {area})")
                      for area, (h, p) in brokers().items()}
        self.chegaram = []
        for area, bus in self.buses.items():
            bus.assinar(f"galpao/{area}/alerta", lambda _, m: self.chegaram.extend(m["alertas"]))

    def colisao(self, no_id, ev):
        area = self.area_do_no.get(no_id)
        if area in self.buses:
            self.buses[area].publicar(f"galpao/{area}/colisao", ev)

    def passo(self, msgs, t):
        """Publica as mensagens no broker do nó de destino e o relógio em todos.
        Devolve os alertas que os nós mandaram desde o passo anterior."""
        por_area = defaultdict(list)
        for m in msgs:
            area = self.area_do_no.get(m.get("destino"))
            if area:
                por_area[area].append(m)
        for area, bus in self.buses.items():
            with bus.lote():
                for m in por_area[area]:
                    bus.publicar(f"galpao/{area}/tag/{m['id']}/posicao", m)
                bus.publicar(f"galpao/{area}/relogio", {"t": round(t, 6)})
        alertas, self.chegaram = self.chegaram, []
        return alertas


class NoRemoto:
    """Só o id do nó (as métricas contam as mensagens que chegaram a algum nó)."""
    def __init__(self, id):
        self.id, self.contador = id, 0


class SemServidor:
    """No modo --mqtt o banco está no container; as métricas leem isto e o script confere lá."""
    eventos = []


if __name__ == "__main__":
    sys.exit("use: uv run borda.py --area A · uv run servidor.py · uv run sim.py --mqtt")
