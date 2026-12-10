"""Testes da tarefa 0.3 (roteiro fixo). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim import Simulacao, carregar_cenario  # noqa: E402

ROTEIRO = carregar_cenario("cruzamento_cego")


def sem_sistema(sim):
    """Desliga o decisor de colisão (5.1): estes testes olham o roteiro sozinho, sem freio."""
    sim.colisao.decidir = lambda msgs, t: []
    return sim


def encontro(semente, roteiro=ROTEIRO, segundos=20):
    """Roda o roteiro e devolve a menor distância real, quando e onde, e a distância no
    primeiro instante em que os dois ficam à vista um do outro (sem estante entre eles).
    Sem o sistema: é o encontro que o decisor de colisão precisa evitar."""
    sim = sem_sistema(Simulacao(semente, roteiro))
    emp, ped = sim.mundo
    menor, quando, onde, viu_a = math.inf, None, None, None
    while sim.t < segundos:
        sim.passo()
        d = math.hypot(emp.x - ped.x, emp.y - ped.y)
        if d < menor:
            menor, quando, onde = d, sim.t, (ped.x, ped.y)
        if viu_a is None and d < 8 and sim.planta.prateleiras_entre(emp.x, emp.y, ped.x, ped.y) == 0:
            viu_a = d
    return menor, quando, onde, viu_a, sim


class TestRoteiro(unittest.TestCase):
    def test_encontro_no_cruzamento_cego(self):
        menor, quando, (x, y), viu_a, _ = encontro(1)
        self.assertLess(menor, 0.5)                    # colidem sem o sistema
        self.assertAlmostEqual(quando, 10.9, delta=0.5)
        self.assertTrue(18.5 <= x <= 21.5 and 10.0 <= y <= 12.0, (x, y))   # boca do corredor
        self.assertLess(viu_a, 2.5)                    # só se veem quando já é tarde

    def test_mesmo_movimento_em_todas_as_sementes(self):
        assinaturas = set()
        for semente in range(1, 51):
            sim = sem_sistema(Simulacao(semente, ROTEIRO))   # com o freio, o ruído muda tudo
            sim.rodar(15)
            assinaturas.add(sim.assinatura())
        self.assertEqual(len(assinaturas), 1)

    def test_so_os_agentes_do_roteiro(self):
        sim = Simulacao(1, ROTEIRO)
        self.assertEqual([a.id for a in sim.mundo], ["emp-01", "ped-01"])

    def test_para_quando_o_roteiro_acaba(self):
        sim = Simulacao(1, ROTEIRO)
        sim.rodar(60)
        for a in sim.mundo:
            self.assertEqual(a.estado, "fim do roteiro")
            self.assertEqual(a.vel, 0.0)
        emp, ped = sim.mundo
        self.assertEqual(emp.destino, "estoque_06")
        self.assertEqual(ped.destino, "conferencia")

    def test_partida_marcada(self):
        sim = Simulacao(1, ROTEIRO)
        ped = sim.mundo[1]
        x0, y0 = ped.x, ped.y
        sim.rodar(5.4)
        self.assertEqual((ped.x, ped.y), (x0, y0))     # ainda não partiu
        sim.rodar(7)
        self.assertNotEqual((ped.x, ped.y), (x0, y0))

    def test_tarefa_com_tempo_proprio(self):
        roteiro = {"agentes": [{"id": "ped-01", "tipo": "pedestre", "inicio": "escritorio",
                                "tarefas": [("conferencia", 3.0), "vestiario"]}]}
        sim = Simulacao(1, roteiro)
        sim.rodar(120)
        self.assertEqual(sim.mundo[0].destino, "vestiario")
        self.assertEqual(sim.mundo[0].estado, "fim do roteiro")


if __name__ == "__main__":
    unittest.main()
