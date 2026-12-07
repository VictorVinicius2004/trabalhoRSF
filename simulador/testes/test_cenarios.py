"""Testes dos cenários dos testes (8.2 e 8.3). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v

Aqui se confere que cada roteiro monta a situação que o teste descreve. Se o sistema evita o
acidente ou gera os eventos certos é o que o próprio teste mede, depois da 5.x e da 8.1.
"""
import importlib
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import COLISAO, METRICAS  # noqa: E402
from sim import Simulacao  # noqa: E402

SEMENTES = range(1, 51)


def teste(nome):
    return importlib.import_module(f"cenarios.{nome}")


def menor_distancia(sim, a, b, segundos):
    """Menor distância real entre dois agentes durante a simulação, e quando."""
    ag = {x.id: x for x in sim.mundo}
    menor, quando = math.inf, None
    while sim.t < segundos - 1e-9:
        sim.passo()
        d = math.hypot(ag[a].x - ag[b].x, ag[a].y - ag[b].y)
        if d < menor:
            menor, quando = d, sim.t
    return menor, quando


class TestFormato(unittest.TestCase):
    def test_todo_teste_tem_os_campos(self):
        for nome in ("teste1_cruzamento", "teste2_paralelo"):
            m = teste(nome)
            for campo in ("ROTEIRO", "DURACAO_S", "DESCRICAO", "PASSA_QUANDO"):
                self.assertTrue(hasattr(m, campo), f"{nome}.{campo}")


class TestTeste1(unittest.TestCase):
    """8.2 · teste 1: o cenário é perigoso de verdade."""

    def test_sem_o_sistema_colide_em_todas_as_sementes(self):
        """Pronto quando da 8.2 (metade de agora; a outra metade, sem colisão com o sistema
        ligado, só pode ser conferida depois da 5.1)."""
        m = teste("teste1_cruzamento")
        for semente in SEMENTES:
            sim = Simulacao(semente, m.ROTEIRO, sistema=False)
            d, _ = menor_distancia(sim, "emp-01", "ped-01", m.DURACAO_S)
            self.assertLess(d, METRICAS["dist_colisao_m"], semente)

    def test_sem_o_sistema_nenhum_alerta_chega(self):
        m = teste("teste1_cruzamento")
        sim = Simulacao(1, m.ROTEIRO, sistema=False)
        sim.colisao.decidir = lambda msgs, t: [{"tipo": "alerta", "estado": "ligado", "alvo": "emp-01",
                                                 "com": [], "motivo": "colisao", "acao": "frear",
                                                 "origem": "emp-01", "ts": t}]
        sim.rodar(12)
        self.assertFalse(sim.mundo[0].freando)
        self.assertEqual(sim.alertas, [])


class TestTeste2(unittest.TestCase):
    """8.2 · teste 2: lado a lado, sem nunca chegar perto."""

    def test_nunca_chegam_ao_raio_critico(self):
        m = teste("teste2_paralelo")
        for semente in (1, 2, 3):
            sim = Simulacao(semente, m.ROTEIRO, sistema=False)
            d, _ = menor_distancia(sim, "emp-01", "ped-01", m.DURACAO_S)
            self.assertGreater(d, COLISAO["raio_critico_m"])
            self.assertAlmostEqual(d, 2.75, delta=0.05)

    def test_andam_lado_a_lado_por_bastante_tempo(self):
        m = teste("teste2_paralelo")
        sim = Simulacao(1, m.ROTEIRO, sistema=False)
        emp, ped = sim.mundo
        lado_a_lado = 0.0
        while sim.t < m.DURACAO_S:
            sim.passo()
            if emp.vel > 0.3 and ped.vel > 0.3 and math.hypot(emp.x - ped.x, emp.y - ped.y) < 4:
                lado_a_lado += sim.dt
        self.assertGreater(lado_a_lado, 15)


if __name__ == "__main__":
    unittest.main()
