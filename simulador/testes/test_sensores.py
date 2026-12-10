"""Testes do nível 3 (sensores.py). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import math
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
    """Sensores com taxa fixa de 10 Hz (sem a troca da 3.2), salvo se o teste mudar."""
    fixa = {"taxa_lenta_hz": 10, "taxa_rapida_hz": 10}
    return Sensores({**SENSORES, **fixa, **cfg}, random.Random(semente))


def medir_n(s, a, n):
    """n mensagens seguidas de um agente sozinho, um passo de 0,1 s por vez."""
    return [s.medir([a], k * 0.1)[0] for k in range(n)]


def contar(s, mundo, segundos, dt=0.1, mexe=None):
    """Quantas mensagens cada tag envia em `segundos`. mexe(t) pode mover os agentes."""
    n = {a.id: 0 for a in mundo}
    for k in range(round(segundos / dt)):
        if mexe:
            mexe(k * dt)
        for m in s.medir(mundo, k * dt):
            n[m["id"]] += 1
    return n


class TestMedir(unittest.TestCase):
    def test_erro_de_posicao_agente_parado(self):
        """Pronto quando da 3.1: em 1.000 mensagens de um agente parado, a média do erro fica
        perto de 0 e o desvio perto de erro_posicao_m."""
        s, a = sensores(), agente()
        msgs = medir_n(s, a, 1000)
        desvio = SENSORES["erro_posicao_m"]
        for eixo, real in (("x", a.x), ("y", a.y)):
            erros = [m[eixo] - real for m in msgs]
            self.assertLess(abs(statistics.mean(erros)), 0.03, eixo)          # ~6 erros-padrão
            self.assertAlmostEqual(statistics.stdev(erros), desvio, delta=0.1 * desvio)

    def test_erro_segue_o_config(self):
        s, a = sensores(erro_posicao_m=0.3), agente()
        erros = [m["x"] - a.x for m in medir_n(s, a, 1000)]
        self.assertAlmostEqual(statistics.stdev(erros), 0.3, delta=0.03)

    def test_sem_erro_mede_exato(self):
        s, a = sensores(erro_posicao_m=0.0, erro_vel=0.0), agente(vel=1.2)
        m = s.medir([a], 0)[0]
        self.assertEqual((m["x"], m["y"], m["vel"]), (a.x, a.y, a.vel))

    def test_velocidade_com_erro_e_nunca_negativa(self):
        s = sensores()
        andando = [m["vel"] for m in medir_n(s, agente(vel=2.0), 1000)]
        self.assertAlmostEqual(statistics.mean(andando), 2.0, delta=0.02)
        self.assertAlmostEqual(statistics.stdev(andando), SENSORES["erro_vel"], delta=0.1 * SENSORES["erro_vel"])
        parado = [m["vel"] for m in medir_n(sensores(), agente(vel=0.0), 1000)]
        self.assertGreaterEqual(min(parado), 0.0)

    def test_formato_c3(self):
        s = sensores()
        m = s.medir([agente(id="emp-01", tipo="empilhadeira", bateria=77.5)], 12.3)[0]
        self.assertEqual(set(m), CAMPOS_C3)
        self.assertEqual((m["id"], m["tipo"], m["ts"]), ("emp-01", "empilhadeira", 12.3))
        self.assertAlmostEqual(m["bateria"], 77.5 - SENSORES["consumo_por_msg"])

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


class TestTaxaAdaptativa(unittest.TestCase):
    """3.2: 1 mensagem por segundo longe de risco, 10 por segundo perto."""

    def setUp(self):
        self.s = Sensores(SENSORES, random.Random(1))
        self.lenta, self.rapida = SENSORES["taxa_lenta_hz"], SENSORES["taxa_rapida_hz"]
        self.troca = SENSORES["distancia_troca_m"]

    def test_pedestre_sozinho_envia_devagar(self):
        n = contar(self.s, [agente()], 10)
        self.assertEqual(n["ped-01"], 10 * self.lenta)

    def test_pedestre_perto_de_empilhadeira_envia_rapido(self):
        ped, emp = agente(x=10.0), agente("emp-01", "empilhadeira", x=10.0 + self.troca / 2)
        n = contar(self.s, [ped, emp], 10)
        self.assertEqual(n, {"ped-01": 10 * self.rapida, "emp-01": 10 * self.rapida})

    def test_empilhadeira_sozinha_envia_devagar(self):
        n = contar(self.s, [agente("emp-01", "empilhadeira")], 10)
        self.assertEqual(n["emp-01"], 10 * self.lenta)

    def test_dois_pedestres_nao_sao_risco(self):
        n = contar(self.s, [agente("ped-01", x=10.0), agente("ped-02", x=11.0)], 10)
        self.assertEqual(n, {"ped-01": 10 * self.lenta, "ped-02": 10 * self.lenta})

    def test_acelera_na_hora_que_a_empilhadeira_chega(self):
        """A empilhadeira entra no raio aos 2,35 s; a tag não espera o próximo envio lento."""
        ped, emp = agente(x=10.0), agente("emp-01", "empilhadeira", x=40.0)
        envios = []
        for k in range(40):
            t = k * 0.1
            emp.x = 40.0 if t < 2.35 else 10.0 + self.troca / 2
            envios += [round(t, 1) for m in self.s.medir([ped, emp], t) if m["id"] == "ped-01"]
        self.assertEqual(envios[:3], [0.0, 1.0, 2.0])
        self.assertEqual(envios[3:6], [2.4, 2.5, 2.6])

    def test_volta_a_ser_lenta_quando_se_afasta(self):
        ped, emp = agente(x=10.0), agente("emp-01", "empilhadeira", x=12.0)
        contar(self.s, [ped, emp], 1)
        emp.x = 40.0
        self.assertEqual(self.s.taxa.get("ped-01"), self.rapida)
        n = contar(self.s, [ped, emp], 10)
        self.assertLessEqual(n["ped-01"], 10 * self.lenta)
        self.assertEqual(self.s.taxa["ped-01"], self.lenta)

    def test_no_cruzamento_cego(self):
        """No roteiro, o pedestre começa longe (1 Hz) e passa a 10 Hz antes do encontro (~10,9 s)."""
        sim = Simulacao(1, carregar_cenario("cruzamento_cego"))
        taxas = {}
        while sim.t < 11:
            sim.passo()
            taxas[round(sim.t, 1)] = sim.sensores.taxa["ped-01"]
        self.assertEqual(taxas[1.0], self.lenta)
        self.assertEqual(taxas[9.0], self.rapida)


class TestBateria(unittest.TestCase):
    """3.3: cada envio gasta consumo_por_msg da bateria da tag."""

    def test_cada_envio_gasta(self):
        s, a = sensores(), agente(bateria=50.0)
        msgs = medir_n(s, a, 10)
        gasto = SENSORES["consumo_por_msg"]
        self.assertAlmostEqual(a.bateria, 50.0 - 10 * gasto)
        self.assertAlmostEqual(msgs[0]["bateria"], 50.0 - gasto)
        self.assertLess(msgs[-1]["bateria"], msgs[0]["bateria"])

    def test_perto_de_empilhadeira_descarrega_mais_rapido(self):
        """Pronto quando da 3.3: a tag perto de empilhadeiras (10 Hz) gasta mais que a longe (1 Hz)."""
        s = Sensores(SENSORES, random.Random(1))
        perto, longe = agente("ped-01", x=10.0, bateria=90.0), agente("ped-02", x=60.0, bateria=90.0)
        emp = agente("emp-01", "empilhadeira", x=12.0, bateria=90.0)
        contar(s, [perto, longe, emp], 60)
        gasto_perto, gasto_longe = 90.0 - perto.bateria, 90.0 - longe.bateria
        self.assertAlmostEqual(gasto_perto / gasto_longe, SENSORES["taxa_rapida_hz"] / SENSORES["taxa_lenta_hz"])

    def test_sem_bateria_para_de_enviar(self):
        s = sensores(consumo_por_msg=1.0)
        a = agente(bateria=3.0)
        n = contar(s, [a], 2)
        self.assertEqual(n["ped-01"], 3)
        self.assertEqual(a.bateria, 0.0)

    def test_agente_nao_gasta_sozinho(self):
        """O gasto por tempo saiu do Agente: sem envio, a bateria não muda."""
        sim = Simulacao(1, {"agentes": [{"id": "ped-01", "tipo": "pedestre", "inicio": "escritorio",
                                         "tarefas": [], "bateria": 40.0}]})
        sim.sensores.medir = lambda mundo, t: []
        sim.rodar(30)
        self.assertEqual(sim.mundo[0].bateria, 40.0)

    def test_bateria_inicial_no_roteiro(self):
        sim = Simulacao(1, {"agentes": [{"id": "ped-01", "tipo": "pedestre", "inicio": "escritorio",
                                         "tarefas": [], "bateria": 15}]})
        self.assertEqual(sim.mundo[0].bateria, 15.0)


class TestSOS(unittest.TestCase):
    """3.4: o SOS sai na hora, fora da taxa, com o campo extra "sos": True."""

    def test_sai_na_hora_fora_da_taxa(self):
        s, a = Sensores(SENSORES, random.Random(1)), agente()
        s.medir([a], 0.0)                         # envio lento: o próximo seria só em 1,0 s
        self.assertEqual(s.medir([a], 0.1), [])
        s.apertar_sos("ped-01")
        msgs = s.medir([a], 0.2)
        self.assertEqual(len(msgs), 1)
        self.assertTrue(msgs[0]["sos"])
        self.assertEqual(set(msgs[0]), CAMPOS_C3 | {"sos"})
        self.assertTrue(a.sos)

    def test_so_a_mensagem_seguinte_leva_sos(self):
        s, a = sensores(), agente()
        s.apertar_sos("ped-01")
        primeira, segunda = medir_n(s, a, 2)
        self.assertTrue(primeira["sos"])
        self.assertNotIn("sos", segunda)
        self.assertEqual(segunda["seq"], primeira["seq"] + 1)

    def test_tag_sem_bateria_nao_envia_sos(self):
        s, a = sensores(), agente(bateria=0.0)
        s.apertar_sos("ped-01")
        self.assertEqual(s.medir([a], 0), [])

    def test_sos_do_ped03_chega_ao_no_c(self):
        """Pronto quando da 3.4 (o que a tecla S faz com o ped-03 selecionado no tanque)."""
        roteiro = {"agentes": [{"id": "ped-03", "tipo": "pedestre", "funcao": "manutencao",
                                "inicio": "tanque", "tarefas": []}]}
        sim = Simulacao(1, roteiro)
        no_c = next(n for n in sim.nos if n.area == "C")
        recebidas = []
        no_c.processar = lambda msgs, t: (recebidas.extend(msgs), ([], []))[1]
        sim.rodar(5)
        sim.sensores.apertar_sos("ped-03")
        sim.passo()
        sos = [m for m in recebidas if m.get("sos") and m["destino"] == "no-C"]
        self.assertEqual([m["id"] for m in sos], ["ped-03"])
        self.assertAlmostEqual(sos[0]["ts"], 5.0)

    def test_evento_sos_do_roteiro(self):
        roteiro = {"agentes": [{"id": "ped-03", "tipo": "pedestre", "funcao": "manutencao",
                                "inicio": "tanque", "tarefas": []}],
                   "eventos": [(3.0, "sos", "ped-03")]}
        sim = Simulacao(1, roteiro)
        enviadas = []
        sim.radio.entregar = lambda m, t: enviadas.extend(m) or list(m)
        sim.rodar(6)
        sos = [m for m in enviadas if m.get("sos")]
        self.assertEqual(len(sos), 1)
        self.assertAlmostEqual(sos[0]["ts"], 3.0)
        self.assertTrue(sim.mundo[0].sos)


def alerta(alvo, estado="ligado", motivo="colisao", acao="frear", origem="emp-01", ts=0.0):
    return {"tipo": "alerta", "estado": estado, "alvo": alvo, "com": [], "motivo": motivo,
            "acao": acao, "origem": origem, "ts": ts}


class Roteirizado:
    """Uma Simulacao em que o teste escolhe quais alertas o decisor manda em cada passo."""

    def __init__(self, roteiro):
        self.sim = Simulacao(1, roteiro)
        self.fila = []
        self.sim.colisao.decidir = lambda msgs, t: [self.fila.pop(0) for _ in list(self.fila)]

    def ate(self, t):
        self.sim.rodar(t)

    def manda(self, *alertas):
        self.fila += alertas
        self.sim.passo()


EMPILHADEIRA_NO_CORREDOR = {"agentes": [{"id": "emp-01", "tipo": "empilhadeira", "inicio": "doca_2",
                                         "tarefas": ["estoque_15"]}]}
PEDESTRE_ANDANDO = {"agentes": [{"id": "ped-01", "tipo": "pedestre", "inicio": "escritorio",
                                 "tarefas": ["conferencia"]}]}


class TestAtuadores(unittest.TestCase):
    """3.5: Sensores.atuar aplica cada alerta C4 ao agente certo."""

    def test_empilhadeira_para_dentro_da_distancia_de_frenagem(self):
        """Pronto quando da 3.5: para dentro de v² / (2 × 2,0) e volta a andar com o desligado."""
        r = Roteirizado(EMPILHADEIRA_NO_CORREDOR)
        emp = r.sim.mundo[0]
        r.ate(9.0)                                  # no corredor, a 2,5 m/s
        v = emp.vel
        self.assertAlmostEqual(v, 2.5)
        # no passo em que o alerta chega, a empilhadeira já andou (0,25 m): é a latência de 1 passo,
        # que entra na conta do RNF01. A frenagem conta a partir daí, com o freio já ligado.
        r.manda(alerta("emp-01"))
        x0, y0 = emp.x, emp.y
        while emp.vel > 0:
            r.sim.passo()
        freio = 2.0
        self.assertLessEqual(math.hypot(emp.x - x0, emp.y - y0), v ** 2 / (2 * freio))
        self.assertTrue(emp.freando)
        self.assertEqual(emp.sinal, "colisao")
        r.ate(r.sim.t + 3)
        self.assertEqual(emp.vel, 0.0)              # continua parada enquanto o alerta vale
        r.manda(alerta("emp-01", "desligado"))
        r.ate(r.sim.t + 2)
        self.assertGreater(emp.vel, 0.5)
        self.assertFalse(emp.freando)
        self.assertIsNone(emp.sinal)

    def test_pedestre_para_depois_do_tempo_de_reacao(self):
        r = Roteirizado(PEDESTRE_ANDANDO)
        ped = r.sim.mundo[0]
        r.ate(4.0)
        self.assertGreater(ped.vel, 1.0)
        r.manda(alerta("ped-01", acao="sinal"))
        self.assertEqual(ped.sinal, "colisao")
        reacao = SENSORES["tempo_reacao_s"]
        r.ate(r.sim.t + reacao - 0.2)
        self.assertGreater(ped.vel, 1.0)            # ainda não reagiu
        r.ate(r.sim.t + 1.0)
        self.assertEqual(ped.vel, 0.0)              # parou (freio de 3 m/s²)
        r.manda(alerta("ped-01", "desligado", acao="sinal"))
        r.ate(r.sim.t + 1.5)
        self.assertGreater(ped.vel, 0.5)

    def test_sinal_que_nao_e_colisao_nao_para_o_pedestre(self):
        r = Roteirizado(PEDESTRE_ANDANDO)
        ped = r.sim.mundo[0]
        r.ate(4.0)
        r.manda(alerta("ped-01", motivo="invasao", acao="sinal", origem="no-C"))
        r.ate(r.sim.t + 3)
        self.assertEqual(ped.sinal, "invasao")
        self.assertGreater(ped.vel, 1.0)

    def test_dois_decisores_nao_se_atrapalham(self):
        """O desligado de uma origem não apaga o alerta ligado por outra."""
        r = Roteirizado(EMPILHADEIRA_NO_CORREDOR)
        emp = r.sim.mundo[0]
        r.ate(9.0)
        r.manda(alerta("emp-01", origem="emp-01"), alerta("emp-01", origem="emp-02"))
        r.manda(alerta("emp-01", "desligado", origem="emp-01"))
        self.assertTrue(emp.freando)
        r.manda(alerta("emp-01", "desligado", origem="emp-02"))
        self.assertFalse(emp.freando)

    def test_mostra_o_motivo_mais_grave(self):
        r = Roteirizado(PEDESTRE_ANDANDO)
        ped = r.sim.mundo[0]
        r.manda(alerta("ped-01", motivo="bateria_baixa", acao="sinal", origem="no-A"),
                alerta("ped-01", motivo="invasao", acao="sinal", origem="no-A"))
        self.assertEqual(ped.sinal, "invasao")

    def test_sos_desligado_apaga_o_sos(self):
        r = Roteirizado(PEDESTRE_ANDANDO)
        ped = r.sim.mundo[0]
        r.sim.sensores.apertar_sos("ped-01")
        r.sim.passo()
        self.assertTrue(ped.sos)
        r.manda(alerta("ped-01", "desligado", motivo="sos", acao="sinal", origem="no-A"))
        self.assertFalse(ped.sos)

    def test_alvo_desconhecido_e_ignorado(self):
        r = Roteirizado(PEDESTRE_ANDANDO)
        r.manda(alerta("emp-99"))
        self.assertIsNone(r.sim.mundo[0].sinal)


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
        """O erro só existe na mensagem: as pessoas andam igual com ou sem ele.
        Sem o decisor de colisão (5.1), que reage ao erro e pode frear num caso e não no outro."""
        a = Simulacao(3)
        a.colisao.decidir = lambda msgs, t: []
        a.rodar(30)
        b = Simulacao(3)
        b.colisao.decidir = lambda msgs, t: []
        b.sensores = Sensores({**SENSORES, "erro_posicao_m": 0.0, "erro_vel": 0.0}, random.Random(0))
        b.rodar(30)
        self.assertEqual(a.assinatura(), b.assinatura())


if __name__ == "__main__":
    unittest.main()
