"""Testes da tela (3.4 e 3.6) com o pygame de verdade, sem abrir janela. Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import pygame  # noqa: F401
    from tela import Tela
except ImportError:                    # sem pygame (fora do uv): pula estes testes
    Tela = None

from sim import Simulacao, carregar_cenario  # noqa: E402

VERMELHO = (216, 30, 20)


@unittest.skipIf(Tela is None, "pygame não instalado")
class TestTela(unittest.TestCase):
    def setUp(self):
        self.sim = Simulacao(1, carregar_cenario("cruzamento_cego"))
        self.tela = Tela(self.sim.planta, escala=1.0)
        self.emp, self.ped = self.sim.mundo

    def test_clique_escolhe_o_pedestre_mais_perto(self):
        cx, cy = self.tela.px(self.ped.x, self.ped.y)
        self.assertEqual(self.tela.escolhe(self.sim.mundo, cx + 5, cy + 5), "ped-01")
        ex, ey = self.tela.px(self.emp.x, self.emp.y)
        self.assertIsNone(self.tela.escolhe(self.sim.mundo, ex, ey))   # só pedestre
        self.assertIsNone(self.tela.selecionado)

    def test_anel_vermelho_na_empilhadeira_freando(self):
        self.emp.frear(True)
        self.emp.sinal = "colisao"
        self.tela.desenha(self.sim.mundo, 0.0, 1.0, False)
        cx, cy = self.tela.px(self.emp.x, self.emp.y)
        r = int(1.6 * self.tela.px_m)
        for ponto in ((cx + r - 1, cy), (cx, cy + r - 1)):    # em cima fica o nome dela
            self.assertEqual(tuple(self.tela.tela.get_at(ponto))[:3], VERMELHO, ponto)

    def test_desenha_todos_os_alertas_sem_erro(self):
        self.ped.sinal, self.ped.sos = "invasao", True
        self.emp.frear(True)
        self.emp.sinal = "colisao"
        self.tela.selecionado = "ped-01"
        for t in (0.0, 0.3):               # com o triângulo aceso e apagado
            self.tela.desenha(self.sim.mundo, t, 1.0, False)
        self.assertEqual(Tela._situacao(self.emp)[0], "FREANDO: colisão")
        self.assertEqual(Tela._situacao(self.ped)[0], "alerta: invasão")


@unittest.skipIf(Tela is None, "pygame não instalado")
class TestRadioNaTela(unittest.TestCase):
    """4.6: linhas tag -> nó, X nas perdas, nó cinza com o cabo cortado."""

    def setUp(self):
        self.sim = Simulacao(1)
        self.sim.rodar(5)
        self.tela = Tela(self.sim.planta, escala=1.0)
        self.tela.radio = self.sim.radio

    def test_desenha_com_e_sem_o_radio(self):
        for mostrar in (False, True):
            self.tela.mostrar_radio = mostrar
            self.tela.desenha(self.sim.mundo, self.sim.t, 1.0, False)

    def test_no_cortado_fica_cinza(self):
        self.sim.radio.cortar("no-B")
        self.tela.desenha(self.sim.mundo, self.sim.t, 1.0, False)
        no = next(n for n in self.sim.planta.nos() if n["id"] == "no-B")
        cor = tuple(self.tela.tela.get_at(self.tela.px(no["x"], no["y"])))[:3]
        self.assertEqual(cor, (95, 99, 106))

    def test_perda_vira_x(self):
        self.tela.mostrar_radio = True
        self.sim.radio.perdidas.append((self.sim.t, 20.0, 12.0))
        self.tela.desenha(self.sim.mundo, self.sim.t, 1.0, False)
        cor = tuple(self.tela.tela.get_at(self.tela.px(20.0, 12.0)))[:3]
        self.assertEqual(cor, VERMELHO)


class TestPainelAtraso(unittest.TestCase):
    """6.4, pronto quando: um evento aparece no painel menos de 1 s depois de acontecer no mapa.
    O painel mostra o resumo() do servidor (6.3), então basta medir quando o evento entra nele.
    Não precisa de pygame."""

    def atrasos(self, cenario, segundos):
        sim = Simulacao(1, carregar_cenario(cenario))
        visto = {}
        while sim.t < segundos - 1e-9:
            sim.passo()
            for ev in sim.servidor.resumo(sim.t)["eventos"]:
                visto.setdefault(ev["id_evento"], sim.t - ev["ts"])
        return visto

    def test_teste3_cada_evento_em_menos_de_1_s(self):
        atrasos = self.atrasos("teste3_nr33", 135)
        self.assertGreaterEqual(len(atrasos), 4)            # entrada, invasão, tempo, SOS
        self.assertLess(max(atrasos.values()), 1.0)

    def test_teste1_colisao_em_menos_de_1_s(self):
        atrasos = self.atrasos("teste1_cruzamento", 20)
        self.assertTrue(atrasos)
        self.assertLess(max(atrasos.values()), 1.0)


@unittest.skipIf(Tela is None, "pygame não instalado")
class TestPainel(unittest.TestCase):
    """6.4: nós e eventos no painel da direita."""

    def tela_em(self, cenario, segundos):
        sim = Simulacao(1, carregar_cenario(cenario))
        sim.rodar(segundos)
        tela = Tela(sim.planta, escala=1.0)
        tela.radio, tela.servidor = sim.radio, sim.servidor
        return sim, tela

    def test_desenha_nos_e_eventos(self):
        sim, tela = self.tela_em("teste3_nr33", 131)
        tela.desenha(sim.mundo, sim.t, 1.0, False)
        self.assertEqual(len(tela.resumo(sim.t)["eventos"]), 4)

    def test_le_o_banco_uma_vez_por_passo(self):
        sim, tela = self.tela_em("teste3_nr33", 10)
        chamadas = []
        resumo = sim.servidor.resumo
        sim.servidor.resumo = lambda t: (chamadas.append(t), resumo(t))[1]
        for _ in range(5):                                  # 5 quadros no mesmo passo
            tela.desenha(sim.mundo, sim.t, 1.0, False)
        self.assertEqual(len(chamadas), 1)

    def test_no_sem_contato_fica_cinza(self):
        sim, tela = self.tela_em("teste4_offline", 40)
        tela.desenha(sim.mundo, sim.t, 1.0, False)
        self.assertFalse(any(n["ligado"] for n in tela.resumo(sim.t)["nos"].values()))

    def test_tecla_l_mostra_a_legenda(self):
        sim, tela = self.tela_em("teste3_nr33", 5)
        tela.mostrar_legenda = True
        tela.desenha(sim.mundo, sim.t, 1.0, False)

    def test_sem_servidor_mostra_a_legenda(self):
        sim, tela = self.tela_em("teste3_nr33", 5)
        tela.servidor = None
        tela.desenha(sim.mundo, sim.t, 1.0, False)


if __name__ == "__main__":
    unittest.main()
