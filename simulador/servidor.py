"""Nível 6 — Servidor, banco e painel (frente B).

Não decide nenhum alerta: guarda eventos, é a origem da configuração e alimenta o painel.

Contrato com o sim.py:
    Servidor(cfg, barramento)        cfg = config.SERVIDOR
    servidor.gravar(evento)       -> True quando gravou (a confirmação que o nó espera)
    servidor.batimento(no, fila, amostras, t)   o nó está vivo; chega só com o cabo ligado
    servidor.enviar_config(autor, t)            publica a configuração (C6) com versão nova
    servidor.resumo(t)            -> dicionário com o que o painel mostra (t = hora atual)

Rodar sozinho (7.3, em container):   uv run servidor.py        (e --resumo para ver o banco)

Feito: 6.1 SQLite e gravar() · 6.2 origem da configuração · 6.3 resumo para o painel
Toda a SQL fica neste arquivo: trocar de banco mexe só aqui.
"""
import json
import sqlite3

TABELAS = """
CREATE TABLE IF NOT EXISTS eventos (id_evento TEXT PRIMARY KEY, evento TEXT, area TEXT, zona TEXT,
                      ids TEXT, ts REAL, vel REAL, detalhe TEXT);
CREATE TABLE IF NOT EXISTS acessos_confinado (id_evento TEXT PRIMARY KEY, tag TEXT, tipo TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS falhas (id_evento TEXT PRIMARY KEY, tipo TEXT, tag TEXT, ts REAL, detalhe TEXT);
CREATE TABLE IF NOT EXISTS auditoria_config (versao INTEGER PRIMARY KEY, autor TEXT, ts REAL, config TEXT);
CREATE TABLE IF NOT EXISTS amostras_posicao (tag TEXT, ts REAL, x REAL, y REAL);
"""
FALHAS = ("sem_sinal", "sinal_voltou", "bateria_baixa")
NO_VIVO_S = 2.0      # sem batimento por mais que isso, o painel mostra o nó desligado


class Servidor:
    def __init__(self, cfg, barramento=None):
        self.cfg = cfg
        self.barramento = barramento
        self.db = sqlite3.connect(cfg.get("banco", ":memory:"))
        self.db.executescript(TABELAS)
        self.nos = {}                    # id do nó -> {"hora", "fila"} do último batimento
        self.versao = 0
        self.permissoes = {id: list(z) for id, z in cfg.get("permissoes", {}).items()}
        self.limites = dict(cfg.get("limites", {}))

    # ---------- 6.1: gravar ----------
    def gravar(self, ev):
        """Grava um evento C5. Um id_evento repetido não cria outra linha, mas confirma igual."""
        id_ev, tipo, ids, ts = ev["id_evento"], ev.get("evento"), ev.get("ids", []), ev.get("ts")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO eventos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (id_ev, tipo, ev.get("area"), ev.get("zona"), json.dumps(ids), ts,
                             ev.get("vel"), ev.get("detalhe")))
            if tipo == "acesso":
                self.db.execute("INSERT OR IGNORE INTO acessos_confinado VALUES (?, ?, ?, ?)",
                                (id_ev, ids[0], ev["detalhe"], ts))
            if tipo in FALHAS:
                self.db.execute("INSERT OR IGNORE INTO falhas VALUES (?, ?, ?, ?, ?)",
                                (id_ev, tipo, ids[0], ts, ev.get("detalhe")))
        return True

    def batimento(self, no, fila, amostras, t):
        """O nó avisa que está vivo, quantos eventos tem na fila e manda as amostras de posição
        (uma por tag a cada 5 s, para o mapa de calor)."""
        self.nos[no] = {"hora": t, "fila": fila}
        with self.db:
            self.db.executemany("INSERT INTO amostras_posicao VALUES (?, ?, ?, ?)", amostras)

    @property
    def eventos(self):
        """Todos os eventos gravados, na ordem em que chegaram."""
        linhas = self.db.execute("SELECT id_evento, evento, area, zona, ids, ts, vel, detalhe "
                                 "FROM eventos ORDER BY rowid").fetchall()
        campos = ("id_evento", "evento", "area", "zona", "ids", "ts", "vel", "detalhe")
        return [{**dict(zip(campos, l)), "ids": json.loads(l[4])} for l in linhas]

    # ---------- 6.2: origem da configuração ----------
    def enviar_config(self, autor, t):
        """Sobe a versão, grava na auditoria e publica para todos os nós (C6)."""
        self.versao += 1
        c = {"versao": self.versao, "autor": autor, "ts": round(t, 6),
             "permissoes": self.permissoes, "limites": self.limites}
        with self.db:
            self.db.execute("INSERT INTO auditoria_config VALUES (?, ?, ?, ?)",
                            (self.versao, autor, t, json.dumps(c)))
        if self.barramento is not None:
            self.barramento.publicar("galpao/config/versao", c)
        return c

    def alternar_permissao(self, tag, zona, autor, t):
        """Dá ou tira a permissão de uma tag para uma zona e envia a configuração nova."""
        zonas = self.permissoes.setdefault(tag, [])
        if zona in zonas:
            zonas.remove(zona)
        else:
            zonas.append(zona)
        return self.enviar_config(autor, t)

    # ---------- 6.3: resumo para o painel ----------
    def resumo(self, t):
        db = self.db
        # última entrada ou saída de cada tag: quem tem "entrada" por último está lá dentro
        acessos = db.execute("SELECT tag, tipo, MAX(ts) FROM acessos_confinado GROUP BY tag").fetchall()
        falhas = db.execute("SELECT tag, tipo, MAX(ts) FROM falhas WHERE tipo != 'bateria_baixa' "
                            "GROUP BY tag").fetchall()
        bateria = db.execute("SELECT DISTINCT tag FROM falhas WHERE tipo = 'bateria_baixa'").fetchall()
        return {
            "t": t,
            "eventos": self.eventos[-10:],
            "confinado": {tag: round(t - ts, 1) for tag, tipo, ts in acessos if tipo == "entrada"},
            "sem_sinal": sorted(tag for tag, tipo, _ in falhas if tipo == "sem_sinal"),
            "bateria_baixa": sorted(tag for (tag,) in bateria),
            "nos": {no: {"ligado": t - b["hora"] <= NO_VIVO_S, "fila": b["fila"]}
                    for no, b in sorted(self.nos.items())},
            "versao_config": self.versao,
        }


if __name__ == "__main__":
    from servicos import main_servidor
    main_servidor()
