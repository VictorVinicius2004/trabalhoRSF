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

from config import BORDA, COLISAO, METRICAS  # noqa: E402
from metricas import folga  # noqa: E402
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


def menor_folga(sim, emp, ped, segundos):
    """Menor folga entre o pedestre e o corpo da empilhadeira (negativa = colisão)."""
    ag = {x.id: x for x in sim.mundo}
    menor = math.inf
    while sim.t < segundos - 1e-9:
        sim.passo()
        menor = min(menor, folga(ag[emp], ag[ped], METRICAS))
    return menor


class TestFormato(unittest.TestCase):
    def test_todo_teste_tem_os_campos(self):
        for nome in ("teste1_cruzamento", "teste2_paralelo", "teste3_nr33", "teste4_offline", "teste5_perda"):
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
            self.assertLess(menor_folga(sim, "emp-01", "ped-01", m.DURACAO_S), 0, semente)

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


def linha_do_tempo(nome, semente=1):
    """Roda um teste e anota: quando cada um entrou em zona restrita/confinado, as mensagens
    enviadas, o estado do cabo e a menor distância da empilhadeira ao ped-01."""
    m = teste(nome)
    sim = Simulacao(semente, m.ROTEIRO, sistema=False)
    ag = {a.id: a for a in sim.mundo}
    enviadas, entrou, cabo, dentro = [], {}, [], {}
    entregar = sim.radio.entregar
    sim.radio.entregar = lambda msgs, t: (enviadas.extend(msgs), entregar(msgs, t))[1]
    menor = math.inf
    while sim.t < m.DURACAO_S - 1e-9:
        sim.passo()
        for a in sim.mundo:
            zonas = sim.planta.zona_de(a.x, a.y)["zonas"]
            for z in ("restrita", "confinado"):
                if z in zonas:
                    entrou.setdefault((a.id, z), sim.t)
                    dentro[(a.id, z)] = dentro.get((a.id, z), 0) + sim.dt
        cabo.append((sim.t, sim.radio.ligado("no-B")))
        if "emp-01" in ag and "ped-01" in ag:
            menor = min(menor, math.hypot(ag["emp-01"].x - ag["ped-01"].x, ag["emp-01"].y - ag["ped-01"].y))
    return sim, enviadas, entrou, dentro, cabo, menor


class TestTeste3(unittest.TestCase):
    """8.3 · teste 3: invasão, confinado além do tempo e SOS."""

    @classmethod
    def setUpClass(cls):
        cls.sim, cls.enviadas, cls.entrou, cls.dentro, _, _ = linha_do_tempo("teste3_nr33")

    def test_ped05_invade_a_zona_restrita(self):
        self.assertIn(("ped-05", "restrita"), self.entrou)

    def test_so_o_ped03_esta_autorizado(self):
        restrita = next(z for z in self.sim.planta.zonas if z.get("tipo") == "restrita")
        self.assertEqual(restrita["autorizados"], "ped-03")

    def test_ped03_passa_do_tempo_no_confinado_antes_do_sos(self):
        entrou = self.entrou[("ped-03", "confinado")]
        self.assertLess(entrou + BORDA["tempo_max_confinado_s"], 130.0)
        self.assertGreater(self.dentro[("ped-03", "confinado")], BORDA["tempo_max_confinado_s"])

    def test_sos_sai_aos_130_s_de_dentro_do_confinado(self):
        sos = [m for m in self.enviadas if m.get("sos")]
        self.assertEqual([(m["id"], m["ts"]) for m in sos], [("ped-03", 130.0)])
        ped03 = next(a for a in self.sim.mundo if a.id == "ped-03")
        self.assertIn("confinado", self.sim.planta.zona_de(ped03.x, ped03.y)["zonas"])


class TestTeste4(unittest.TestCase):
    """8.3 · teste 4: testes 1 e 3 juntos, com o servidor fora do ar dos 5 aos 65 s."""

    @classmethod
    def setUpClass(cls):
        cls.sim, cls.enviadas, cls.entrou, _, cls.cabo, cls.menor = linha_do_tempo("teste4_offline")

    def test_junta_os_agentes_dos_testes_1_e_3(self):
        self.assertEqual(sorted(a.id for a in self.sim.mundo), ["emp-01", "ped-01", "ped-03", "ped-05"])

    def test_cabo_cortado_dos_5_aos_65_s(self):
        cortado = [t for t, ligado in self.cabo if not ligado]
        self.assertAlmostEqual(min(cortado), 5.1, delta=0.11)
        self.assertAlmostEqual(max(cortado), 65.0, delta=0.11)
        self.assertAlmostEqual(len(cortado) * 0.1, 60.0, delta=0.11)

    def test_cruzamento_e_invasao_acontecem_durante_o_corte(self):
        self.assertLess(self.menor, 0.5)                                 # o cruzamento do teste 1
        self.assertTrue(5.0 < self.entrou[("ped-05", "restrita")] < 65.0)

    def test_so_o_cruzamento_planejado_chega_perto(self):
        """O ped-05 sai aos 20 s para não cruzar com a empilhadeira: o teste mede a queda do
        servidor, não um encontro que ninguém planejou."""
        sim = Simulacao(1, teste("teste4_offline").ROTEIRO, sistema=False)
        ag = {a.id: a for a in sim.mundo}
        menor = {"ped-03": math.inf, "ped-05": math.inf}
        while sim.t < teste("teste4_offline").DURACAO_S - 1e-9:
            sim.passo()
            for o in menor:
                menor[o] = min(menor[o], math.hypot(ag["emp-01"].x - ag[o].x, ag["emp-01"].y - ag[o].y))
        for o, d in menor.items():
            self.assertGreater(d, 2 * COLISAO["raio_critico_m"], o)


class TestTeste5(unittest.TestCase):
    """8.3 · teste 5: o roteiro do teste 1 com perda extra."""

    def test_variacoes_e_roteiro(self):
        m = teste("teste5_perda")
        self.assertEqual(m.VARIACOES, {"perda_extra": [0.0, 0.1, 0.3, 0.5]})
        self.assertIs(m.ROTEIRO, teste("teste1_cruzamento").ROTEIRO)

    def test_perda_extra_chega_ao_radio(self):
        m = teste("teste5_perda")
        for valor in m.VARIACOES["perda_extra"]:
            sim = Simulacao(1, m.ROTEIRO, perda_extra=valor)
            self.assertEqual(sim.radio.perda_extra, valor)

    def test_mais_perda_menos_mensagens_chegam(self):
        m = teste("teste5_perda")
        chegaram = []
        for valor in m.VARIACOES["perda_extra"]:
            sim = Simulacao(1, m.ROTEIRO, perda_extra=valor)
            sim.rodar(m.DURACAO_S)
            chegaram.append(sim.metricas.entregues / sim.metricas.enviadas)
        self.assertEqual(chegaram, sorted(chegaram, reverse=True))


if __name__ == "__main__":
    unittest.main()
