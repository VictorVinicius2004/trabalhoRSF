"""Testes das tarefas 6.1–6.3 (servidor). Rodar de dentro de simulador/:

    uv run python -m unittest testes.test_servidor -v

Pronto quando (plano):
    6.1 ao fim de um teste, uma consulta SQL devolve todos os eventos com hora, zona e ids,
        e gravar o mesmo evento duas vezes deixa uma linha só
    6.2 uma mudança de permissão chega aos três nós e aparece na auditoria
    6.3 durante o roteiro do teste 3, resumo() mostra o ped-03 no espaço confinado
"""
import json
import os
import sys
import unittest

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)

from config import SERVIDOR  # noqa: E402
from servidor import Servidor  # noqa: E402
from sim import Simulacao, carregar_cenario, duracao_cenario  # noqa: E402

EVENTO = {"id_evento": "no-C-000001", "evento": "invasao", "area": "C", "zona": "restrita",
          "ids": ["ped-05"], "ts": 12.4, "vel": None, "detalhe": "sem permissão para a zona"}


def rodar(cenario, segundos=None, **extra):
    sim = Simulacao(1, carregar_cenario(cenario), **extra)
    sim.rodar(segundos or duracao_cenario(cenario))
    return sim


class TestBanco(unittest.TestCase):            # 6.1
    def test_evento_repetido_fica_uma_vez(self):
        s = Servidor(SERVIDOR)
        self.assertTrue(s.gravar(EVENTO))
        self.assertTrue(s.gravar(EVENTO))           # a confirmação volta do mesmo jeito
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM eventos").fetchone()[0], 1)
        self.assertEqual(s.eventos, [EVENTO])

    def test_teste3_completo_no_banco(self):
        sim = rodar("teste3_nr33")
        linhas = sim.servidor.db.execute("SELECT evento, ts, zona, ids FROM eventos").fetchall()
        tipos = [l[0] for l in linhas]
        for tipo in ("acesso", "invasao", "confinado_tempo", "sos"):
            self.assertIn(tipo, tipos)
        for evento, ts, zona, ids in linhas:
            self.assertIsNotNone(ts)
            self.assertIsNotNone(zona)
            self.assertTrue(json.loads(ids))
        acessos = sim.servidor.db.execute("SELECT tag, tipo FROM acessos_confinado").fetchall()
        self.assertIn(("ped-03", "entrada"), acessos)

    def test_amostras_a_cada_5_s(self):
        sim = rodar("teste3_nr33", 60)
        n = sim.servidor.db.execute("SELECT COUNT(*) FROM amostras_posicao WHERE tag = 'ped-03'").fetchone()[0]
        self.assertIn(n, (12, 13))                  # 60 s / 5 s

    def test_falhas(self):
        s = Servidor(SERVIDOR)
        s.gravar({**EVENTO, "id_evento": "no-C-2", "evento": "sem_sinal", "ids": ["ped-01"]})
        s.gravar({**EVENTO, "id_evento": "no-C-3", "evento": "bateria_baixa", "ids": ["ped-02"]})
        tags = s.db.execute("SELECT tipo, tag FROM falhas ORDER BY tipo").fetchall()
        self.assertEqual(tags, [("bateria_baixa", "ped-02"), ("sem_sinal", "ped-01")])


class TestConfiguracao(unittest.TestCase):     # 6.2
    def test_mudanca_chega_aos_tres_nos_e_a_auditoria(self):
        sim = Simulacao(1)
        self.assertEqual([no.versao for no in sim.nos], [1, 1, 1])
        sim.servidor.alternar_permissao("ped-05", "restrita", "seguranca-01", 3.0)
        self.assertEqual([no.versao for no in sim.nos], [2, 2, 2])
        self.assertTrue(all("restrita" in no.permissoes["ped-05"] for no in sim.nos))
        auditoria = sim.servidor.db.execute("SELECT versao, autor FROM auditoria_config").fetchall()
        self.assertEqual(auditoria, [(1, "inicio"), (2, "seguranca-01")])

    def test_permissao_dada_evita_a_invasao(self):
        sim = Simulacao(1, carregar_cenario("teste3_nr33"))
        sim.servidor.alternar_permissao("ped-05", "restrita", "seguranca-01", 0.0)
        sim.rodar(60)
        self.assertNotIn("invasao", [ev["evento"] for ev in sim.servidor.eventos])


class TestResumo(unittest.TestCase):           # 6.3
    def test_teste3_mostra_ped03_no_confinado(self):
        sim = rodar("teste3_nr33", 60)
        r = sim.servidor.resumo(sim.t)
        self.assertIn("ped-03", r["confinado"])
        self.assertGreater(r["confinado"]["ped-03"], 50)
        self.assertTrue(all(n["ligado"] for n in r["nos"].values()))
        self.assertTrue(r["eventos"])

    def test_teste4_mostra_no_desligado_com_fila(self):
        sim = rodar("teste4_offline", 60)            # cabo cortado dos 5 aos 65 s; invasão aos ~53 s
        r = sim.servidor.resumo(sim.t)
        self.assertFalse(r["nos"]["no-C"]["ligado"])
        self.assertGreater(len(sim.nos[2].fila), 0)     # o servidor não vê a fila durante o corte


if __name__ == "__main__":
    unittest.main()
