"""Nível 8 — Métricas (tarefa 8.1, frente B).

Acompanha a execução e, no fim, gera uma linha com as colunas do C8. Junto com os níveis 2 e 3
e a tela, é o único lugar que pode ler a posição real.

Contrato com o sim.py:
    Metricas(cfg)                                    cfg = config.METRICAS
    metricas.observar(sim, msgs, chegaram, alertas)  -> chamado no fim de cada passo
    metricas.linha(teste)                            -> dicionário com as colunas do C8
    gravar_linhas(caminho, linhas)                   -> escreve as linhas num CSV

O que conta como o quê:
    risco real   as posições REAIS vão ficar a menos de raio_critico_m nos próximos horizonte_s
                 (a mesma conta do decisor, mas sem erro de medição e sem perda de pacote)
    colisão      distância real entre empilhadeira e pedestre menor que dist_colisao_m
    alertou      houve pelo menos um alerta de colisão justificado (não falso)
    falso alarme alerta de colisão sem risco real para aquela dupla nos horizonte_s anteriores.
                 (Não dá para olhar o que aconteceu depois: um alerta que funcionou faz os dois
                 pararem longe, e pareceria falso.)
    pacote perdido  mensagem de uma tag que não chegou a nenhum nó (buraco no seq)
"""
import csv
import math
import os

from colisao import menor_distancia
from config import COLISAO, SENSORES

COLUNAS = ["teste", "semente", "variacao", "erro_posicao_m", "perda_pacote", "raio_critico_m",
           "horizonte_s", "alertou", "t_risco_real_s", "t_primeiro_alerta_s", "atraso_alerta_s",
           "latencia_max_ms", "menor_dist_real_m", "colisao", "falsos_alarmes", "pacotes_enviados",
           "pacotes_perdidos", "eventos_gerados", "eventos_no_banco"]


class Metricas:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sim = None
        self.antes = {}            # id -> posição real no passo anterior (para a velocidade)
        self.riscos = {}           # (empilhadeira, outro) -> instantes com risco real
        self.menor = math.inf      # menor distância real empilhadeira–pedestre
        self.t_risco = None        # quando o risco real surgiu pela primeira vez
        self.enviadas = 0
        self.entregues = 0         # mensagens entregues, contando as cópias P2P
        self.seqs = {}             # id -> seqs que chegaram a algum nó

    def observar(self, sim, msgs, chegaram, alertas):
        self.sim, t = sim, sim.t
        self.enviadas += len(msgs)
        self.entregues += len(chegaram)
        nos = {no.id for no in sim.nos}
        for m in chegaram:
            if m.get("destino") in nos:
                self.seqs.setdefault(m["id"], set()).add(m["seq"])
        agora = {a.id: (a.x, a.y) for a in sim.mundo}
        for e in sim.mundo:
            if e.tipo != "empilhadeira":
                continue
            for o in sim.mundo:
                if o is e or (o.tipo == "empilhadeira" and o.id < e.id):   # cada dupla uma vez
                    continue
                if self.risco_real(e.id, o.id, agora):
                    self.riscos.setdefault((e.id, o.id), []).append(t)
                    if self.t_risco is None and o.tipo == "pedestre":
                        self.t_risco = t
                if o.tipo == "pedestre":
                    self.menor = min(self.menor, math.hypot(o.x - e.x, o.y - e.y))
        self.antes = agora

    def risco_real(self, a, b, agora):
        """A previsão do decisor (5.1) feita com as posições reais."""
        if a not in self.antes or b not in self.antes:
            return False
        dt = self.sim.dt
        (ax, ay), (bx, by) = agora[a], agora[b]
        avx, avy = (ax - self.antes[a][0]) / dt, (ay - self.antes[a][1]) / dt
        bvx, bvy = (bx - self.antes[b][0]) / dt, (by - self.antes[b][1]) / dt
        px, py, vx, vy = bx - ax, by - ay, bvx - avx, bvy - avy
        return menor_distancia(px, py, vx, vy, COLISAO["horizonte_s"]) < COLISAO["raio_critico_m"]

    def alertas(self):
        """(hora, justificado) de cada alerta de colisão ligado. Justificado = houve risco real
        para aquela dupla nos horizonte_s anteriores; senão é falso alarme."""
        h = COLISAO["horizonte_s"]
        saida = []
        for t, emp, outro, _ in self.sim.colisao.ligados:
            riscos = self.riscos.get((emp, outro), []) + self.riscos.get((outro, emp), [])
            saida.append((t, any(t - h - 1e-9 <= tr <= t + 1e-9 for tr in riscos)))
        return saida

    def linha(self, teste="", variacao=""):
        sim = self.sim
        col = sim.colisao
        alertas = self.alertas()
        t_alerta = min((t for t, justo in alertas if justo), default=None)   # o 1º que acertou
        perdidos = self.enviadas - sum(len(s) for s in self.seqs.values())
        return {
            "teste": teste,
            "semente": sim.semente,
            "variacao": variacao,
            "erro_posicao_m": SENSORES["erro_posicao_m"],
            "perda_pacote": sim.radio.perda_extra,
            "raio_critico_m": COLISAO["raio_critico_m"],
            "horizonte_s": COLISAO["horizonte_s"],
            "alertou": int(t_alerta is not None),
            "t_risco_real_s": _r(self.t_risco),
            "t_primeiro_alerta_s": _r(t_alerta),
            "atraso_alerta_s": _r(t_alerta - self.t_risco if None not in (t_alerta, self.t_risco) else None),
            "latencia_max_ms": _r(max(col.tempos_ms, default=0.0), 4),
            "menor_dist_real_m": _r(self.menor if self.menor < math.inf else None),
            "colisao": int(self.menor < self.cfg["dist_colisao_m"]),
            "falsos_alarmes": sum(not justo for _, justo in alertas),
            "pacotes_enviados": self.enviadas,
            "pacotes_perdidos": perdidos,
            "eventos_gerados": sum(no.contador for no in sim.nos),
            "eventos_no_banco": len(sim.servidor.eventos),
        }


def _r(x, casas=3):
    """Arredonda; None vira célula vazia no CSV (ex. teste sem empilhadeira)."""
    return "" if x is None else round(x, casas)


def gravar_linhas(caminho, linhas):
    """Escreve as linhas num CSV novo, com o cabeçalho do C8."""
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    with open(caminho, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(linhas)
