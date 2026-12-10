"""Testes do som dos alertas (som.py). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim import Simulacao, carregar_cenario  # noqa: E402
from som import TONS, Som, onda  # noqa: E402


def agente(id="ped-01", sinal=None, sos=False):
    return SimpleNamespace(id=id, sinal=sinal, sos=sos)


class Gravador:
    """Faz o papel da placa de som: anota o que tocaria."""

    def __init__(self):
        self.tocou = []

    def __call__(self, nome):
        self.tocou.append(nome)


class TestOnda(unittest.TestCase):
    def test_tamanho_e_canais(self):
        partes = [(1000, 0.1), (0, 0.05)]
        self.assertEqual(len(onda(partes, taxa=22050, canais=1)), int(0.1 * 22050) * 2 + int(0.05 * 22050) * 2)
        self.assertEqual(len(onda(partes, taxa=22050, canais=2)), 2 * len(onda(partes, taxa=22050, canais=1)))

    def test_todo_som_existe_e_tem_audio(self):
        for nome, partes in TONS.items():
            self.assertTrue(any(f for f, _ in partes), nome)
            self.assertGreater(len(onda(partes)), 1000, nome)


class TestQuandoToca(unittest.TestCase):
    def setUp(self):
        self.g = Gravador()
        self.som = Som(self.g)

    def test_colisao_toca_e_repete_a_cada_1_s(self):
        a = agente(sinal="colisao")
        for k in range(26):                             # 2,5 s com o alerta ligado
            self.som.atualizar([a], k * 0.1)
        self.assertEqual(self.g.tocou, ["colisao"] * 3)  # em 0, 1 e 2 s

    def test_invasao_toca_uma_vez(self):
        a = agente(sinal="invasao")
        for k in range(30):
            self.som.atualizar([a], k * 0.1)
        self.assertEqual(self.g.tocou, ["invasao"])

    def test_outros_motivos_usam_o_bipe_padrao(self):
        self.som.atualizar([agente(sinal="confinado_tempo")], 0.0)
        self.assertEqual(self.g.tocou, ["padrao"])

    def test_sos_toca_quando_aperta(self):
        a = agente()
        self.som.atualizar([a], 0.0)
        a.sos = True
        self.som.atualizar([a], 0.1)
        self.som.atualizar([a], 0.2)
        self.assertEqual(self.g.tocou, ["sos"])

    def test_alerta_que_volta_toca_de_novo(self):
        a = agente(sinal="invasao")
        self.som.atualizar([a], 0.0)
        a.sinal = None
        self.som.atualizar([a], 0.1)
        a.sinal = "invasao"
        self.som.atualizar([a], 0.2)
        self.assertEqual(self.g.tocou, ["invasao", "invasao"])

    def test_empilhadeira_e_pedestre_juntos_tocam_uma_vez(self):
        self.som.atualizar([agente("emp-01", "colisao"), agente("ped-01", "colisao")], 0.0)
        self.assertEqual(self.g.tocou, ["colisao"])

    def test_mudo_nao_toca(self):
        self.som.mudo = True
        self.som.atualizar([agente(sinal="colisao")], 0.0)
        self.assertEqual(self.g.tocou, [])

    def test_sem_placa_de_som_nao_quebra(self):
        Som().atualizar([agente(sinal="colisao", sos=True)], 0.0)


class TestNosCenarios(unittest.TestCase):
    def ouvir(self, cenario, segundos):
        sim, g = Simulacao(1, carregar_cenario(cenario)), Gravador()
        som, ouvido = Som(g), []
        while sim.t < segundos - 1e-9:
            sim.passo()
            for nome in sorted(som.atualizar(sim.mundo, sim.t)):
                ouvido.append((round(sim.t, 1), nome))
        return ouvido

    def test_teste1_buzina_colisao_antes_do_cruzamento(self):
        ouvido = self.ouvir("teste1_cruzamento", 20)
        self.assertTrue(ouvido)
        self.assertEqual({nome for _, nome in ouvido}, {"colisao"})
        self.assertLess(ouvido[0][0], 10.9)             # antes do encontro

    def test_teste3_invasao_tempo_e_sos(self):
        nomes = [nome for _, nome in self.ouvir("teste3_nr33", 135)]
        for esperado in ("invasao", "padrao", "sos"):
            self.assertIn(esperado, nomes)


class TestComPygame(unittest.TestCase):
    def test_abre_o_mixer_ou_fica_mudo(self):
        try:
            import pygame  # noqa: F401
        except ImportError:
            self.skipTest("pygame não instalado")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        Som.com_pygame().atualizar([agente(sinal="colisao")], 0.0)


if __name__ == "__main__":
    unittest.main()
