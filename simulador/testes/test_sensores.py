"""Testes do nível 3 (sensores.py). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import os
import random
import statistics
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import SENSORES  # noqa: E402
from sensores import Sensores  # noqa: E402
from sim import Simulacao, carregar_cenario  # noqa: E402

CAMPOS_C3 = {"id", "tipo", "seq", "ts", "x", "y", "vel", "bateria"}


def agente(id="ped-01", tipo="pedestre", x=10.0, y=5.0, vel=0.0, bateria=90.0):
    """Só o que o sensor lê de um agente (contrato C2)."""
    return SimpleNamespace(id=id, tipo=tipo, x=x, y=y, vel=vel, bateria=bateria)


def sensores(semente=1, **cfg):
    return Sensores({**SENSORES, **cfg}, random.Random(semente))


class TestMedir(unittest.TestCase):
    def test_erro_de_posicao_agente_parado(self):
        """Pronto quando da 3.1: em 1.000 mensagens de um agente parado, a média do erro fica
        perto de 0 e o desvio perto de erro_posicao_m."""
        s, a = sensores(), agente()
        msgs = [s.medir([a], k * 0.1)[0] for k in range(1000)]
        desvio = SENSORES["erro_posicao_m"]
        for eixo, real in (("x", a.x), ("y", a.y)):
            erros = [m[eixo] - real for m in msgs]
            self.assertLess(abs(statistics.mean(erros)), 0.03, eixo)          # ~6 erros-padrão
            self.assertAlmostEqual(statistics.stdev(erros), desvio, delta=0.1 * desvio)

    def test_erro_segue_o_config(self):
        s, a = sensores(erro_posicao_m=0.3), agente()
        erros = [s.medir([a], 0)[0]["x"] - a.x for _ in range(1000)]
        self.assertAlmostEqual(statistics.stdev(erros), 0.3, delta=0.03)

    def test_sem_erro_mede_exato(self):
        s, a = sensores(erro_posicao_m=0.0, erro_vel=0.0), agente(vel=1.2)
        m = s.medir([a], 0)[0]
        self.assertEqual((m["x"], m["y"], m["vel"]), (a.x, a.y, a.vel))

    def test_velocidade_com_erro_e_nunca_negativa(self):
        s = sensores()
        andando = [s.medir([agente(vel=2.0)], 0)[0]["vel"] for _ in range(1000)]
        self.assertAlmostEqual(statistics.mean(andando), 2.0, delta=0.02)
        self.assertAlmostEqual(statistics.stdev(andando), SENSORES["erro_vel"], delta=0.1 * SENSORES["erro_vel"])
        parado = [s.medir([agente(vel=0.0)], 0)[0]["vel"] for _ in range(1000)]
        self.assertGreaterEqual(min(parado), 0.0)

    def test_formato_c3(self):
        s = sensores()
        m = s.medir([agente(id="emp-01", tipo="empilhadeira", bateria=77.5)], 12.3)[0]
        self.assertEqual(set(m), CAMPOS_C3)
        self.assertEqual((m["id"], m["tipo"], m["ts"], m["bateria"]), ("emp-01", "empilhadeira", 12.3, 77.5))

    def test_seq_por_tag_comecando_em_0(self):
        s, a, b = sensores(), agente("ped-01"), agente("emp-01", "empilhadeira")
        s.medir([a], 0)
        s.medir([a, b], 0.1)
        s.medir([a, b], 0.2)
        ultimas = {m["id"]: m["seq"] for m in s.medir([a, b], 0.3)}
        self.assertEqual(ultimas, {"ped-01": 3, "emp-01": 2})

    def test_nao_mexe_no_agente(self):
        s, a = sensores(), agente(vel=1.0)
        s.medir([a], 0)
        self.assertEqual((a.x, a.y, a.vel), (10.0, 5.0, 1.0))


class TestNaSimulacao(unittest.TestCase):
    def test_mesma_semente_mesmas_medidas(self):
        roteiro = carregar_cenario("cruzamento_cego")
        medidas = []
        for semente in (4, 4, 5):
            sim = Simulacao(semente, roteiro)
            enviadas = []
            sim.radio.entregar = lambda m, t, enviadas=enviadas: enviadas.extend(m) or list(m)
            sim.rodar(3)
            medidas.append([(m["x"], m["y"]) for m in enviadas])
        self.assertEqual(medidas[0], medidas[1])
        self.assertNotEqual(medidas[0], medidas[2])

    def test_erro_nao_muda_o_movimento(self):
        """O erro só existe na mensagem: as pessoas andam igual com ou sem ele."""
        a = Simulacao(3)
        a.rodar(30)
        b = Simulacao(3)
        b.sensores = Sensores({**SENSORES, "erro_posicao_m": 0.0, "erro_vel": 0.0}, random.Random(0))
        b.rodar(30)
        self.assertEqual(a.assinatura(), b.assinatura())


if __name__ == "__main__":
    unittest.main()
