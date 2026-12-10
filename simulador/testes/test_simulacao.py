"""Testes da tarefa 0.2 (o maestro). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import os
import subprocess
import sys
import unittest

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)

from agentes import criar_agentes  # noqa: E402
from config import AGENTES, CONFIG  # noqa: E402
from planta import Planta  # noqa: E402
from sim import Simulacao  # noqa: E402

CAMPOS_C3 = {"id", "tipo", "seq", "ts", "x", "y", "vel", "bateria"}


class TestSimulacao(unittest.TestCase):
    def test_mesmo_movimento_que_antes(self):
        """Sem alertas, os agentes andam exatamente como no laço antigo da janela."""
        planta = Planta()
        mundo = criar_agentes(planta, AGENTES, 3)
        for _ in range(600):
            for ag in mundo:
                ag.passo(CONFIG["dt"])
        sim = Simulacao(3)
        sim.colisao.decidir = lambda msgs, t: []     # sem o decisor de colisão (5.1)
        sim.rodar(60)
        self.assertEqual(sim.passos, 600)
        for antes, agora in zip(mundo, sim.mundo):
            self.assertEqual((antes.x, antes.y, antes.vel, antes.estado),
                             (agora.x, agora.y, agora.vel, agora.estado))

    def test_mesma_semente_mesmo_estado(self):
        a, b, c = Simulacao(5), Simulacao(5), Simulacao(6)
        for s in (a, b, c):
            s.rodar(30)
        self.assertEqual(a.assinatura(), b.assinatura())
        self.assertNotEqual(a.assinatura(), c.assinatura())

    def test_rodar_em_pedacos_igual_a_rodar_direto(self):
        """A janela avança alguns passos por quadro; o resultado não pode depender disso."""
        direto, pedacos = Simulacao(8), Simulacao(8)
        direto.rodar(20)
        for _ in range(40):
            for _ in range(5):
                pedacos.passo()
        self.assertEqual(direto.assinatura(), pedacos.assinatura())

    def test_mensagens_no_formato_c3(self):
        sim = Simulacao(1)
        msgs = []
        sim.radio.entregar = lambda m, t: msgs.extend(m) or list(m)
        sim.passo()
        self.assertEqual(len(msgs), len(sim.mundo))     # no 1º passo toda tag envia
        sim.rodar(30)
        for m in msgs:
            self.assertEqual(set(m), CAMPOS_C3)
        for ag in sim.mundo:                            # seq de cada tag sem buracos
            seqs = [m["seq"] for m in msgs if m["id"] == ag.id]
            self.assertEqual(seqs, list(range(len(seqs))))

    def test_esqueleto_continua_rodando(self):
        saida = subprocess.run([sys.executable, os.path.join(PASTA, "cenarios", "esqueleto.py")],
                               capture_output=True, text=True, check=True).stdout
        # os números dependem do raio crítico do config.py; aqui só importa que roda e alerta
        self.assertIn("ALERTA: empilhadeira freia", saida)
        self.assertIn("menor distância real:", saida)


if __name__ == "__main__":
    unittest.main()
