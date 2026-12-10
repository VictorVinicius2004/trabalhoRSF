"""Nível 5 — Decisor de colisão (tarefa 5.1).

Cada empilhadeira decide sozinha, sem depender do nó. A cada passo:
    1. Guarda as mensagens dos últimos 2 s de cada tag que ela ouviu.
    2. Estima a velocidade de cada tag.
    3. Prevê os próximos 3 s: risco = vão ficar a menos de 2 m E estão se aproximando de
       verdade (mais rápido que V_APROX mais K_INCERTEZA vezes a incerteza da velocidade).
    4. Se há risco: "frear" para a empilhadeira e "sinal" para o pedestre.
    5. O alerta fica ligado pelo menos 1 s depois do último risco.

Uso pelo sim.py:
    Colisao(cfg)                      cfg = config.COLISAO
    colisao.decidir(msgs, t)       -> lista de alertas C4
"""
import math
import time

REFORCOS_DESLIGA = 2   # quantas vezes repetir o "desligado" para o pedestre
DT_MIN_VEL_S = 0.5     # menos que isso de histórico: velocidade = 0
V_APROX = 0.3          # m/s: abaixo disso, não estão se aproximando
K_INCERTEZA = 2.5      # quantos desvios da velocidade estimada a aproximação precisa passar


class Colisao:
    def __init__(self, cfg):
        self._cfg = cfg
        self._hist = {}        # empilhadeira -> {tag -> mensagens dos últimos 2 s}
        self._tipo = {}        # tag -> "pedestre" ou "empilhadeira"
        self._pares = {}       # (empilhadeira, outro) -> estado do alerta
        self.eventos = []      # eventos "colisao" para o nó (5.2)
        self.tempos_ms = []    # tempo de cada decisão (8.1)
        self.ligados = []      # cada alerta ligado (8.1)

    def decidir(self, msgs, t):
        for m in msgs:
            self._tipo[m["id"]] = m["tipo"]
        alertas = []
        for m in msgs:
            dono = m.get("destino")
            if self._tipo.get(dono) == "empilhadeira":    # ignora as cópias para os nós
                self._guardar(dono, m)
        for emp in self._hist:
            inicio = time.perf_counter()
            alertas += self._decidir_emp(emp, t)
            self.tempos_ms.append((time.perf_counter() - inicio) * 1000)
        return alertas

    # ---------- memória ----------
    def _guardar(self, emp, m):
        h = self._hist.setdefault(emp, {}).setdefault(m["id"], [])
        if h and m["ts"] <= h[-1]["ts"]:           # mensagem velha: ignora
            return
        h.append(m)
        while m["ts"] - h[0]["ts"] > self._cfg["janela_vel_s"] + 1e-9:
            h.pop(0)

    def _reta(self, emp, id):
        """(vx, vy, desvio) da tag, calculado uma vez enquanto o histórico não muda."""
        h = self._hist[emp][id]
        chave = (emp, id, len(h), h[-1]["ts"], h[0]["ts"])
        cache = self.__dict__.setdefault("_retas", {})
        if chave not in cache:
            if len(cache) > 4096:
                cache.clear()
            cache[chave] = _velocidade_e_desvio(h)
        return cache[chave]

    def estado(self, emp, id, t):
        """(x, y, vx, vy) de onde a tag deve estar agora."""
        h = self._hist[emp][id]
        vx, vy, _ = self._reta(emp, id)
        ult = h[-1]
        atraso = t - ult["ts"]
        return ult["x"] + vx * atraso, ult["y"] + vy * atraso, vx, vy

    def incerteza(self, emp, id):
        """Desvio provável da velocidade estimada da tag (m/s): grande com poucas medições ou
        na arrancada, quando os pontos fogem da reta; pequeno com movimento firme."""
        return self._reta(emp, id)[2]

    # ---------- previsão ----------
    def previsao(self, emp, outro, t):
        """(menor distância nos próximos 3 s, velocidade de aproximação)."""
        ax, ay, avx, avy = self.estado(emp, emp, t)
        bx, by, bvx, bvy = self.estado(emp, outro, t)
        px, py, vx, vy = bx - ax, by - ay, bvx - avx, bvy - avy   # visto da empilhadeira
        aprox = -(px * vx + py * vy) / max(math.hypot(px, py), 1e-6)
        return menor_distancia(px, py, vx, vy, self._cfg["horizonte_s"]), aprox

    def em_risco(self, emp, outro, t):
        """A distância prevista se há risco; infinito se não há.
        Só conta como aproximação o que passa da incerteza da velocidade: no começo de um
        movimento a reta tem poucos pontos e oscila, e duas pessoas lado a lado (RF04) pareciam
        estar se aproximando só por causa do erro de medição."""
        dmin, aprox = self.previsao(emp, outro, t)
        desvio = math.hypot(self.incerteza(emp, emp), self.incerteza(emp, outro))
        if dmin < self._cfg["raio_critico_m"] and aprox > V_APROX + K_INCERTEZA * desvio:
            return dmin
        return math.inf

    # ---------- alertas ----------
    def _decidir_emp(self, emp, t):
        hist = self._hist[emp]
        # esquece quem está calado há mais de 2 s
        for id in [i for i, h in hist.items() if t - h[-1]["ts"] > self._cfg["janela_vel_s"]]:
            if id != emp:
                del hist[id]
        alertas = []
        if emp in hist:                            # sem a própria posição, não decide
            for outro in hist:
                if outro != emp:
                    alertas += self._par(emp, outro, self.em_risco(emp, outro, t), t)
        # quem sumiu com alerta ligado: deixa o alerta desligar normalmente
        for (e, outro) in list(self._pares):
            if e == emp and outro not in hist:
                alertas += self._par(emp, outro, math.inf, t)
        return alertas

    def _par(self, emp, outro, dmin, t):
        """Liga, segura ou desliga o alerta de uma dupla."""
        c = self._cfg
        p = self._pares.get((emp, outro))
        risco = dmin < c["raio_critico_m"]
        if p is None:
            if not risco:
                return []
            p = self._pares[(emp, outro)] = {"ligado": False, "ultimo_risco": t,
                                              "reforco": t, "reforcos": 0}
        saida = []
        pedestre = self._tipo.get(outro) == "pedestre"
        # liga
        if risco:
            p["ultimo_risco"] = t
            if not p["ligado"]:
                p.update(ligado=True, reforco=t, reforcos=0)
                self.ligados.append((t, emp, outro, dmin))
                self.eventos.append({"evento": "colisao", "ids": [emp, outro], "ts": round(t, 6),
                                     "origem": emp, "dist_prevista_m": round(dmin, 3)})
                saida.append(self._c4(emp, outro, "ligado", t, emp, "frear"))
                if pedestre:
                    saida.append(self._c4(outro, emp, "ligado", t, emp, "sinal"))
                return saida
        # desliga depois de 1 s sem risco
        if p["ligado"] and t - p["ultimo_risco"] >= c["segura_alerta_s"] - 1e-9:
            p.update(ligado=False, reforco=t, reforcos=0)
            saida.append(self._c4(emp, outro, "desligado", t, emp, "frear"))
            if pedestre:
                saida.append(self._c4(outro, emp, "desligado", t, emp, "sinal"))
            else:
                del self._pares[(emp, outro)]
            return saida
        # reforço: repete o alerta do pedestre a cada 1 s, porque o rádio pode perdê-lo
        if pedestre and t - p["reforco"] >= c["segura_alerta_s"] - 1e-9:
            p["reforco"] = t
            saida.append(self._c4(outro, emp, "ligado" if p["ligado"] else "desligado", t, emp, "sinal"))
            if not p["ligado"]:
                p["reforcos"] += 1
                if p["reforcos"] >= REFORCOS_DESLIGA:
                    del self._pares[(emp, outro)]
        return saida

    @staticmethod
    def _c4(alvo, com, estado, t, origem, acao):
        """Monta um alerta no formato C4."""
        return {"tipo": "alerta", "estado": estado, "alvo": alvo, "com": [com],
                "motivo": "colisao", "acao": acao, "origem": origem, "ts": round(t, 6)}


def _velocidade(h):
    """Velocidade pela reta que passa mais perto dos pontos (mínimos quadrados)."""
    return _velocidade_e_desvio(h)[:2]


def _velocidade_e_desvio(h):
    """(vx, vy, desvio): a velocidade pela reta dos mínimos quadrados e o desvio provável dela,
    tirado de quanto os pontos se espalham em volta da reta (erro padrão da inclinação).
    Com menos de 2 pontos ou menos de DT_MIN_VEL_S de histórico: velocidade 0, desvio 0.
    Com 2 pontos (tag no ritmo lento) não dá para medir o espalhamento: desvio 0."""
    n = len(h)
    if n < 2 or h[-1]["ts"] - h[0]["ts"] < DT_MIN_VEL_S:
        return 0.0, 0.0, 0.0
    tm = sum(m["ts"] for m in h) / n
    xm = sum(m["x"] for m in h) / n
    ym = sum(m["y"] for m in h) / n
    stt = sum((m["ts"] - tm) ** 2 for m in h)
    vx = sum((m["ts"] - tm) * (m["x"] - xm) for m in h) / stt
    vy = sum((m["ts"] - tm) * (m["y"] - ym) for m in h) / stt
    if n == 2:
        return vx, vy, 0.0
    resto = sum((m["x"] - xm - vx * (m["ts"] - tm)) ** 2 + (m["y"] - ym - vy * (m["ts"] - tm)) ** 2 for m in h)
    desvio = math.sqrt(resto / (2 * (n - 2)) / stt)      # por eixo, média dos dois
    return vx, vy, desvio


def menor_distancia(px, py, vx, vy, horizonte):
    """Menor distância entre agora e o horizonte (o fundo da curva em U)."""
    v2 = vx * vx + vy * vy
    s = 0.0 if v2 < 1e-12 else max(0.0, min(horizonte, -(px * vx + py * vy) / v2))
    return math.hypot(px + vx * s, py + vy * s)
