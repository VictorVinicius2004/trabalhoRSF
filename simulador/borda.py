"""Nível 5 — Nós de borda (frente B).

Um nó por área (A, B, C). Guarda o estado de cada tag e aplica as regras de zona restrita,
espaço confinado, SOS, tag sem sinal e bateria baixa. Só enxerga mensagens C3.

Contrato com o sim.py:
    barramento = Barramento()                      um só, compartilhado por todos os nós
    NoBorda(info, planta, cfg, barramento)         info = um item de planta.nos(): {"id", "area", "x", "y"}
    no.processar(msgs, t) -> (alertas C4, eventos C5 ainda não confirmados pelo servidor)
    no.confirmar(evento, gravou)                   o servidor gravou? então o evento sai da fila

Barramento (C7): as mesmas duas funções do MQTT, para a 7.2 trocar só por dentro delas.
    publicar(topico, msg)      assinar(topico, funcao)      funcao(topico, msg)
    tópicos: galpao/<area>/tag/<id>/posicao · galpao/<area>/evento/<tipo>
             galpao/<area>/handover · galpao/config/versao

Como os alertas funcionam: a cada passo o nó monta a lista do que DEVERIA estar ligado agora
(ex. ped-05 com "invasao"). O que entrou na lista liga (alerta + evento); o que saiu desliga.

Feito: 5.2 barramento e estado das tags · 5.3 zonas · 5.4 SOS e falhas · 5.5 fila offline
       5.6 configuração com versão (C6) · 5.7 handover
"""

ZONAS = ("restrita", "confinado")   # zonas com regra
MSGS_PARA_ENTRAR = 2                # 5.3: mensagens seguidas do mesmo lado para mudar de lado


class Barramento:
    """Fila em memória no lugar do Mosquitto. Aceita o curinga + (um nível do tópico)."""

    def __init__(self):
        self.assinaturas = []          # lista de (padrão, função)

    def assinar(self, topico, funcao):
        self.assinaturas.append((topico, funcao))

    def publicar(self, topico, msg):
        for padrao, funcao in self.assinaturas:
            if casa(padrao, topico):
                funcao(topico, msg)


def casa(padrao, topico):
    """casa("galpao/A/tag/+/posicao", "galpao/A/tag/ped-01/posicao") -> True"""
    p, t = padrao.split("/"), topico.split("/")
    return len(p) == len(t) and all(a == "+" or a == b for a, b in zip(p, t))


class NoBorda:
    def __init__(self, info, planta, cfg, barramento=None):
        self.id, self.area = info["id"], info["area"]
        self.planta, self.cfg = planta, dict(cfg)
        self.barramento = barramento or Barramento()
        self.t = 0.0
        self.tags = {}         # id -> {"msg", "hora", "zonas", "em": {zona: hora de entrada}, "contra"}
        self.saiu = {}         # 5.7: id -> seq da mensagem em que a tag passou para outro nó
        self.ligados = {}      # (alvo, motivo) -> ação dos alertas ligados agora
        self.fila = []         # 5.5: eventos esperando o servidor confirmar
        self.amostras = []     # 6.1: (tag, ts, x, y) a cada amostra_s, para o mapa de calor
        self.contador = 0      # para o id_evento
        self.versao = 0        # 5.6: versão da configuração em uso
        self.ignoradas = []    # 5.6: versões recebidas e ignoradas
        # 5.6: até chegar uma configuração do servidor, as permissões vêm do mapa
        self.permissoes = {}   # id -> zonas onde pode entrar
        for z in planta.zonas:
            for id in z.get("autorizados", "").split(","):
                if id.strip():
                    self.permissoes.setdefault(id.strip(), set()).add(z["tipo"])
        b = self.barramento
        b.assinar(f"galpao/{self.area}/tag/+/posicao", self.receber_posicao)
        b.assinar("galpao/+/handover", self.receber_handover)
        b.assinar("galpao/config/versao", self.receber_config)

    # ---------- o que chega ----------
    def processar(self, msgs, t):
        """As mensagens que o rádio entregou a este nó viram publicações no barramento.
        Depois aplica as regras e devolve os alertas e a fila de eventos para o servidor."""
        self.t = t
        for m in msgs:
            if m.get("destino") == self.id:
                self.barramento.publicar(f"galpao/{self.area}/tag/{m['id']}/posicao", m)
        return self.regras(), list(self.fila)

    def receber_posicao(self, topico, m):
        id = m["id"]
        if m["seq"] <= self.saiu.get(id, -1):          # 5.7: mensagem atrasada de quem já saiu
            return
        st = self.tags.get(id)
        if st is not None and m["seq"] <= st["msg"]["seq"]:   # repetida ou velha
            return
        if st is None:                                 # 5.7: tag nova aqui, avisa os outros nós
            st = self.tags[id] = {"em": {}, "contra": {}}
            self.saiu.pop(id, None)
            self.barramento.publicar(f"galpao/{self.area}/handover",
                                     {"id": id, "no": self.id, "seq": m["seq"]})
        st["msg"], st["hora"] = m, self.t
        if self.t - st.get("amostra", -1e9) >= self.cfg["amostra_s"] - 1e-9:
            st["amostra"] = self.t
            self.amostras.append((id, m["ts"], m["x"], m["y"]))
        st["zonas"] = self.planta.zona_de(m["x"], m["y"])["zonas"]
        if m.get("sos"):                               # 5.4: SOS vira evento na hora
            self.evento("sos", [id], self.zona_de_risco(st), "botão SOS")
        if m["tipo"] == "pedestre":
            for zona in ZONAS:
                self.entrou_ou_saiu(id, st, zona)

    def entrou_ou_saiu(self, id, st, zona):
        """5.3: só muda de lado depois de 2 mensagens seguidas do outro lado. Com erro de
        0,15 m, quem anda rente à parede pularia para dentro e para fora a cada mensagem."""
        dentro = zona in st["zonas"]
        if dentro == (zona in st["em"]):
            st["contra"][zona] = 0
            return
        st["contra"][zona] = st["contra"].get(zona, 0) + 1
        if st["contra"][zona] < MSGS_PARA_ENTRAR:
            return
        st["contra"][zona] = 0
        if dentro:
            st["em"][zona] = self.t
        else:
            del st["em"][zona]
        if zona == "confinado":                        # NR-33: registra entrada e saída
            self.evento("acesso", [id], zona, "entrada" if dentro else "saida")

    def receber_handover(self, topico, h):
        """5.7: outro nó passou a ouvir esta tag. Este nó a esquece, sem gerar sem_sinal."""
        if h["no"] != self.id and h["id"] in self.tags:
            del self.tags[h["id"]]
            self.saiu[h["id"]] = h["seq"]

    def receber_config(self, topico, c):
        """5.6 (C6): só aceita versão maior que a atual."""
        if c["versao"] <= self.versao:
            self.ignoradas.append(c["versao"])
            return
        self.versao = c["versao"]
        self.cfg.update(c.get("limites", {}))
        if "permissoes" in c:
            self.permissoes = {id: set(zonas) for id, zonas in c["permissoes"].items()}

    # ---------- regras ----------
    def regras(self):
        """5.3 e 5.4: liga o que deveria estar ligado e desliga o que não deveria mais."""
        t, c = self.t, self.cfg
        quer = {}                                      # (alvo, motivo) -> (zona, detalhe)
        no_confinado = [id for id, st in self.tags.items() if "confinado" in st["em"]]
        for id, st in self.tags.items():
            if "restrita" in st["em"] and "restrita" not in self.permissoes.get(id, ()):
                quer[(id, "invasao")] = ("restrita", "sem permissão para a zona")
            if "confinado" in st["em"] and t - st["em"]["confinado"] > c["tempo_max_confinado_s"]:
                quer[(id, "confinado_tempo")] = ("confinado", "passou do tempo máximo")
            if st["msg"]["bateria"] < c["limite_bateria"]:
                quer[(id, "bateria_baixa")] = (None, f"{st['msg']['bateria']:.0f}%")
            if t - st["hora"] > c["timeout_tag_s"]:
                prioritario = "confinado" in st["em"]
                quer[(id, "sem_sinal")] = (self.zona_de_risco(st),
                                           "prioritário: dentro do confinado" if prioritario else "")
        if len(no_confinado) > c["lotacao_max"]:
            for id in no_confinado:
                quer[(id, "confinado_lotacao")] = ("confinado", f"{len(no_confinado)} pessoas")

        alertas, novos = [], {}
        for (alvo, motivo), (zona, detalhe) in quer.items():
            if (alvo, motivo) not in self.ligados:
                acao = "nenhuma" if motivo == "sem_sinal" else "sinal"   # sem sinal, ninguém ouve
                self.ligados[(alvo, motivo)] = acao
                alertas.append(self.c4(alvo, motivo, "ligado", acao))
                novos.setdefault(motivo, (zona, detalhe, []))[2].append(alvo)
        for (alvo, motivo), acao in list(self.ligados.items()):
            if (alvo, motivo) not in quer:
                del self.ligados[(alvo, motivo)]
                alertas.append(self.c4(alvo, motivo, "desligado", acao))
                if motivo == "sem_sinal" and alvo in self.tags:   # voltou a responder
                    self.evento("sinal_voltou", [alvo], self.zona_de_risco(self.tags[alvo]))
        for motivo, (zona, detalhe, ids) in novos.items():   # um evento por motivo, com todos os ids
            self.evento(motivo, ids, zona, detalhe)
        return alertas

    @staticmethod
    def zona_de_risco(st):
        return next((z for z in ZONAS if z in st["em"]), None)

    # ---------- o que sai ----------
    def c4(self, alvo, motivo, estado, acao):
        return {"tipo": "alerta", "estado": estado, "alvo": alvo, "com": [], "motivo": motivo,
                "acao": acao, "origem": self.id, "ts": round(self.t, 6)}

    def evento(self, tipo, ids, zona=None, detalhe=""):
        """Monta um evento C5, publica em galpao/<area>/evento/<tipo> e põe na fila do servidor."""
        self.contador += 1
        ev = {"id_evento": f"{self.id}-{self.contador:06d}", "evento": tipo, "area": self.area,
              "zona": zona, "ids": list(ids), "ts": round(self.t, 6), "vel": None,
              "detalhe": detalhe}
        self.barramento.publicar(f"galpao/{self.area}/evento/{tipo}", ev)
        self.fila.append(ev)
        return ev

    def registrar_colisao(self, ev):
        """5.1: o decisor da empilhadeira avisa a colisão evitada; o nó só registra."""
        self.t = ev["ts"]
        self.evento("colisao", ev["ids"], None, f"distância prevista {ev['dist_prevista_m']} m")

    def confirmar(self, ev, gravou):
        """5.5: o evento só sai da fila quando o servidor confirma que gravou."""
        if gravou and ev in self.fila:
            self.fila.remove(ev)
