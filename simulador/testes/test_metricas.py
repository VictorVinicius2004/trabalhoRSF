"""Testes das tarefas 8.1 (métricas) e 8.4 (lote). Rodar de dentro de simulador/:

    uv run python -m unittest testes.test_metricas -v

Pronto quando (plano):
    8.1 uma execução do teste 1 grava uma linha com todas as colunas preenchidas
    8.4 50 linhas por variação, e rodar de novo gera as mesmas linhas
"""
import os
import sys
import unittest
from types import SimpleNamespace

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)
sys.path.insert(0, os.path.join(PASTA, "testes"))

import rodar_lote  # noqa: E402
from metricas import COLUNAS, colidiu, folga  # noqa: E402
from sim import Simulacao, carregar_cenario, duracao_cenario  # noqa: E402


def rodar(cenario, segundos=None, **extra):
    sim = Simulacao(1, carregar_cenario(cenario), **extra)
    sim.rodar(segundos or duracao_cenario(cenario))
    return sim


class TestMetricas(unittest.TestCase):         # 8.1
    def test_teste1_todas_as_colunas(self):
        linha = rodar("teste1_cruzamento").metricas.linha("teste1")
        self.assertEqual(list(linha), COLUNAS)
        vazias = [c for c in COLUNAS if linha[c] == "" and c != "variacao"]
        self.assertEqual(vazias, [])
        self.assertEqual((linha["alertou"], linha["colisao"]), (1, 0))
        self.assertLess(linha["atraso_alerta_s"], 1.0)

    def test_sem_sistema_colide(self):
        linha = rodar("teste1_cruzamento", sistema=False).metricas.linha("teste1")
        self.assertEqual(linha["colisao"], 1)

    def test_perda_extra_aparece_nos_pacotes(self):
        linha = rodar("teste1_cruzamento", perda_extra=0.5).metricas.linha("teste5")
        self.assertAlmostEqual(linha["pacotes_perdidos"] / linha["pacotes_enviados"], 0.5, delta=0.1)


class TestFolga(unittest.TestCase):            # colisão pelo formato da empilhadeira
    @staticmethod
    def emp(dx=1.0, dy=0.0):
        return SimpleNamespace(x=10.0, y=10.0, dx=dx, dy=dy)

    @staticmethod
    def ped(x, y):
        return SimpleNamespace(x=x, y=y)

    def test_de_frente_encosta_perto_de_1_65_m(self):
        from config import METRICAS
        self.assertTrue(colidiu(self.emp(), self.ped(11.6, 10.0), METRICAS))     # 1,6 m à frente
        self.assertFalse(colidiu(self.emp(), self.ped(11.7, 10.0), METRICAS))    # 1,7 m à frente

    def test_de_lado_encosta_perto_de_0_9_m(self):
        from config import METRICAS
        self.assertTrue(colidiu(self.emp(), self.ped(10.0, 10.85), METRICAS))
        self.assertFalse(colidiu(self.emp(), self.ped(10.0, 11.2), METRICAS))    # o caso do teste 4 antigo

    def test_de_tras_encosta_perto_de_1_35_m(self):
        from config import METRICAS
        self.assertTrue(colidiu(self.emp(), self.ped(8.7, 10.0), METRICAS))
        self.assertFalse(colidiu(self.emp(), self.ped(8.6, 10.0), METRICAS))

    def test_gira_com_a_empilhadeira(self):
        from config import METRICAS
        para_cima = self.emp(0.0, -1.0)                                           # apontando para y menor
        self.assertTrue(colidiu(para_cima, self.ped(10.0, 8.4), METRICAS))       # 1,6 m à frente dela
        self.assertFalse(colidiu(para_cima, self.ped(11.6, 10.0), METRICAS))     # 1,6 m ao lado

    def test_folga_e_a_distancia_ate_o_corpo(self):
        from config import METRICAS
        self.assertAlmostEqual(folga(self.emp(), self.ped(12.3, 10.0), METRICAS), 1.0 - 0.35)
        self.assertLess(folga(self.emp(), self.ped(10.0, 10.0), METRICAS), -0.35)


class TestLote(unittest.TestCase):             # 8.4
    def test_50_execucoes_por_variacao(self):
        self.assertEqual(len(rodar_lote.execucoes("teste1", 50, True)), 50)
        lista = rodar_lote.execucoes("teste5", 50, True)
        self.assertEqual(len(lista), 200)
        self.assertEqual(sorted({v for _, _, v, _ in lista}),
                         ["perda_extra=0.0", "perda_extra=0.1", "perda_extra=0.3", "perda_extra=0.5"])

    def test_mesma_semente_mesma_linha(self):
        ex = ("teste1", 3, "", {"sistema": True})
        a, b = rodar_lote.rodar(ex), rodar_lote.rodar(ex)
        del a["latencia_max_ms"], b["latencia_max_ms"]   # tempo real: muda de uma vez para outra
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
