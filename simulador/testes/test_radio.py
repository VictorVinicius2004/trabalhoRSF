"""Testes do nível 4 (radio.py). Rodar de dentro de simulador/:

    uv run python -m unittest discover -s testes -v
"""
import itertools
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import RADIO  # noqa: E402
from planta import Planta  # noqa: E402
from radio import Radio  # noqa: E402

PLANTA = Planta()


def radio(semente=1, **cfg):
    return Radio(PLANTA, {**RADIO, "dt": 0.1, **cfg}, random.Random(semente))


def msg(id="ped-01", tipo="pedestre", x=6.0, y=20.0, t=0.0, seq=0, **extra):
    return {"id": id, "tipo": tipo, "seq": seq, "ts": t, "x": x, "y": y, "vel": 0.0, "bateria": 90.0, **extra}


def alerta(alvo, origem, estado="ligado", acao="sinal", motivo="colisao"):
    return {"tipo": "alerta", "estado": estado, "alvo": alvo, "com": [], "motivo": motivo,
            "acao": acao, "origem": origem, "ts": 0.0}


def destinos(entregues):
    return sorted(m["destino"] for m in entregues)


class TestModeloDePerda(unittest.TestCase):
    """4.1: a perda sobe com a distância, e mais quando há estantes no caminho."""

    def test_curva_sobe_com_a_distancia(self):
        r = radio()
        for k in (0, 1, 2):
            curva = [r.perda(d, k) for d in range(1, 41)]
            self.assertEqual(curva, sorted(curva), k)
            self.assertLess(curva[0], 0.01)

    def test_estante_aumenta_a_perda(self):
        r = radio()
        for d in (10, 15, 20, 30):
            self.assertLess(r.perda(d, 0), r.perda(d, 1))
            self.assertLess(r.perda(d, 1), r.perda(d, 2))

    def test_margem_zero_perde_metade(self):
        r = radio()
        self.assertAlmostEqual(r._perda_margem(0.0), 0.5)

    def test_obstaculos_no_galpao(self):
        r = radio()
        self.assertEqual(r.obstaculos(2, 12, 30, 12), 0)          # ao longo do corredor principal
        self.assertGreaterEqual(r.obstaculos(15.5, 5, 24.5, 5), 2)  # de um corredor de estoque ao outro

    def test_ancora_em_cima_da_estante_nao_conta_a_propria(self):
        r = radio()
        x, y = next((x, y) for id, x, y in PLANTA.ancoras() if id == "anc-06")
        self.assertEqual(r.obstaculos(x, y + 2.0, x, y), 0)

    def test_sorteio_segue_o_modelo(self):
        r = radio(sensibilidade_dbm=-73.0)              # tudo fica perto da sensibilidade
        p, m = r._enlace(10.0, 12.0, 20.0, 12.0)
        perdidas = sum(not r._transmite({"id": "x"}, "y", p, 0.0) for _ in range(5000))
        self.assertAlmostEqual(perdidas / 5000, p, delta=0.03)
        self.assertGreater(p, 0.1)


class TestCaminhos(unittest.TestCase):
    def test_telemetria_vai_ao_no_da_area(self):
        r = radio()
        for x, no in ((6.0, "no-A"), (22.0, "no-B"), (36.0, "no-C")):
            self.assertEqual(destinos(r.entregar([msg(x=x, y=12.0)], 0.0)), [no])

    def test_empilhadeira_recebe_p2p_e_a_propria_tag(self):
        r = radio()
        r.entregar([msg("emp-01", "empilhadeira", x=10.0, y=12.0)], 0.0)
        entregues = r.entregar([msg("emp-01", "empilhadeira", x=10.0, y=12.0, seq=1),
                                msg("ped-01", x=11.0, y=12.0)], 0.1)
        por_msg = {(m["id"], m["destino"]) for m in entregues}
        self.assertIn(("emp-01", "emp-01"), por_msg)    # a própria tag, sem rádio
        self.assertIn(("ped-01", "emp-01"), por_msg)    # P2P a 1 m: chega
        self.assertIn(("ped-01", "no-A"), por_msg)

    def test_p2p_atras_das_estantes_perde_mais(self):
        """O cruzamento cego também é cego para o rádio."""
        r = radio()
        livre = r._enlace(10.0, 12.0, 19.0, 12.0)[0]    # 9 m pelo corredor principal
        cego = r._enlace(15.5, 5.0, 24.5, 5.0)[0]       # 9 m atravessando estantes
        self.assertLess(livre, 0.01)
        self.assertGreater(cego, 0.2)

    def test_alerta_local_sempre_chega(self):
        r = radio(sensibilidade_dbm=0.0)                # rádio que perde tudo
        self.assertEqual(destinos(r.entregar([alerta("emp-01", "emp-01", acao="frear")], 0.0)), ["emp-01"])

    def test_alerta_do_no_vai_pelas_ancoras(self):
        r = radio()
        r.entregar([msg("ped-01", x=6.0, y=20.0)], 0.0)
        self.assertEqual(destinos(r.entregar([alerta("ped-01", "no-A")], 0.1)), ["ped-01"])
        surdo = radio(sensibilidade_dbm=0.0)
        surdo.entregar([msg("ped-01", x=6.0, y=20.0)], 0.0)
        self.assertEqual(surdo.entregar([alerta("ped-01", "no-A")], 0.1), [])

    def test_nao_le_a_posicao_real(self):
        """O rádio só tem a planta e as mensagens: não recebe o mundo."""
        r = radio()
        self.assertFalse(any("mundo" in k for k in vars(r)))

    def test_guarda_enlace_para_a_tela(self):
        r = radio()
        r.entregar([msg("ped-01", x=6.0, y=20.0)], 0.0)
        no, ancora, margem = r.enlace["ped-01"]
        self.assertEqual(no, "no-A")
        self.assertGreater(margem, 0)


class TestAtraso(unittest.TestCase):
    """4.2: cada entrega chega atraso_base_ms + variação depois do envio."""

    def test_latencia_tem_media_e_variacao_configuradas(self):
        """Pronto quando da 4.2."""
        import statistics
        r = radio()
        lat = []
        for k in range(2000):
            t = k * 0.1
            for m in r.entregar([msg(x=6.0, y=20.0, t=t, seq=k)], t):
                lat.append((m["chegada"] - m["ts"]) * 1000)
        self.assertAlmostEqual(statistics.mean(lat), RADIO["atraso_base_ms"], delta=0.5)
        self.assertAlmostEqual(statistics.stdev(lat), RADIO["atraso_var_ms"], delta=0.5)
        self.assertGreaterEqual(min(lat), 0.0)

    def test_atraso_curto_chega_no_mesmo_passo(self):
        r = radio()
        self.assertEqual(len(r.entregar([msg(x=6.0, y=20.0)], 0.0)), 1)

    def test_atraso_longo_chega_no_passo_seguinte(self):
        r = radio(atraso_base_ms=150.0, atraso_var_ms=0.0)
        self.assertEqual(r.entregar([msg(x=6.0, y=20.0)], 0.0), [])
        chegou = r.entregar([], 0.1)
        self.assertEqual(len(chegou), 1)
        self.assertAlmostEqual(chegou[0]["chegada"], 0.15)

    def test_sai_em_ordem_de_chegada(self):
        r = radio(atraso_var_ms=30.0)
        msgs = [msg(f"ped-{k:02d}", x=6.0, y=20.0) for k in range(20)]
        chegadas = [m["chegada"] for m in r.entregar(msgs, 0.0) + r.entregar([], 0.1)]
        self.assertEqual(chegadas, sorted(chegadas))

    def test_local_nao_tem_atraso(self):
        r = radio(atraso_base_ms=500.0)
        entregue = r.entregar([alerta("emp-01", "emp-01", acao="frear")], 0.0)
        self.assertEqual(entregue[0]["chegada"], 0.0)


class TestReenvio(unittest.TestCase):
    """4.3: alertas e SOS são reenviados até 3 vezes; posição de rotina nunca."""

    def test_com_30_por_cento_de_perda(self):
        """Pronto quando da 4.3: ~97% dos alertas chegam (1 − 0,3³), contra 70% das posições."""
        r, n = radio(), 20000
        alertas = sum(r._transmite({"id": "a"}, "x", 0.3, 0.0, prioritaria=True) for _ in range(n))
        posicoes = sum(r._transmite({"id": "p"}, "x", 0.3, 0.0) for _ in range(n))
        self.assertAlmostEqual(alertas / n, 1 - 0.3 ** 3, delta=0.01)
        self.assertAlmostEqual(posicoes / n, 0.7, delta=0.01)

    def test_cada_tentativa_atrasa_a_chegada(self):
        r = radio(atraso_var_ms=0.0)
        sorteios = itertools.chain([0.0, 0.0, 0.99], itertools.repeat(0.5))
        r._rnd.random = sorteios.__next__                   # perde, perde, chega
        self.assertTrue(r._transmite({"id": "a"}, "x", 0.5, 1.0, prioritaria=True))
        chegada, _, copia = r._fila[0]
        self.assertEqual(copia["tentativas"], 3)
        esperado = 1.0 + (2 * RADIO["reenvio_ms"] + RADIO["atraso_base_ms"]) / 1000
        self.assertAlmostEqual(chegada, esperado)

    def test_sos_e_alerta_sao_prioritarios_posicao_nao(self):
        r = radio()
        r._rnd.random = lambda: 0.0                        # toda tentativa se perde
        r.entregar([msg(x=6.0, y=20.0)], 0.0)
        r.entregar([msg(x=6.0, y=20.0, seq=1, sos=True)], 0.1)
        r.entregar([alerta("ped-01", "no-A")], 0.2)
        perdas = [p[0] for p in r.perdidas]
        self.assertEqual(perdas.count(0.0), 1)             # posição: 1 tentativa
        self.assertEqual(perdas.count(0.1), 3)             # SOS: 3 tentativas
        self.assertEqual(perdas.count(0.2), 3)             # alerta: 3 tentativas


def travessia(r, semente=7, erro=0.15, y=12.0, x0=2.0, x1=38.0, vel=2.5, hz=10):
    """Uma empilhadeira atravessando o corredor principal de A até C, com erro de medição."""
    rnd = random.Random(semente)
    n = int((x1 - x0) / vel * hz)
    nos = []
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        m = msg("emp-01", "empilhadeira", x=x + rnd.gauss(0, erro), y=y + rnd.gauss(0, erro), t=k / hz, seq=k)
        r.entregar([m], k / hz)
        nos.append(r.no_de["emp-01"])
    return nos


class TestHandover(unittest.TestCase):
    """4.4: a tag usa o nó da área onde acha que está e troca com margem."""

    def test_atravessando_de_a_ate_c_troca_duas_vezes(self):
        """Pronto quando da 4.4."""
        r = radio()
        nos = travessia(r)
        self.assertEqual(nos[0], "no-A")
        self.assertEqual(nos[-1], "no-C")
        self.assertEqual([(de, para) for _, _, de, para in r.trocas], [("no-A", "no-B"), ("no-B", "no-C")])

    def test_troca_so_depois_da_margem(self):
        r = radio()
        travessia(r, erro=0.0)
        t_ab = r.trocas[0][0]
        x_na_troca = 2.0 + 2.5 * t_ab                        # posição quando trocou
        self.assertGreater(x_na_troca, 12.0 + RADIO["margem_handover_m"])
        self.assertLess(x_na_troca, 12.0 + RADIO["margem_handover_m"] + 0.3)

    def test_sem_margem_o_erro_faz_ir_e_voltar(self):
        """Por que a margem existe: parada na divisa, sem margem a tag troca de nó várias vezes."""
        sem, com = radio(margem_handover_m=0.0), radio()
        rnd = random.Random(3)
        for k in range(100):
            for r in (sem, com):
                r.entregar([msg("ped-01", x=12.0 + rnd.gauss(0, 0.15), y=12.0, t=k / 10, seq=k)], k / 10)
        self.assertGreater(len(sem.trocas), 5)
        self.assertEqual(len(com.trocas), 0)

    def test_mensagem_vai_ao_no_em_uso(self):
        r = radio()
        r.entregar([msg(x=11.0, y=12.0)], 0.0)
        self.assertEqual(destinos(r.entregar([msg(x=12.5, y=12.0, seq=1)], 0.1)), ["no-A"])   # ainda na margem
        self.assertEqual(destinos(r.entregar([msg(x=13.5, y=12.0, seq=2)], 0.2)), ["no-B"])


class TestFalhas(unittest.TestCase):
    """4.5: perda extra e corte do cabo, iguais em todas as sementes."""

    def test_perda_extra_de_50_por_cento(self):
        """Pronto quando da 4.5: com perda_extra = 0,5, cerca de metade das posições some."""
        r = radio(perda_extra=0.5)
        n = 4000
        chegaram = sum(len(r.entregar([msg(x=6.0, y=20.0, t=k * 0.1, seq=k)], k * 0.1)) for k in range(n))
        self.assertAlmostEqual(chegaram / n, 0.5, delta=0.03)

    def test_perda_extra_soma_com_a_do_modelo(self):
        r = radio(perda_extra=0.3)
        r._rnd.random = lambda: 0.5                         # sorteio fixo
        self.assertFalse(r._transmite({"id": "x"}, "y", 0.4, 0.0))   # 1 − 0,6 × 0,7 = 0,58 > 0,5
        self.assertTrue(r._transmite({"id": "x"}, "y", 0.2, 0.0))    # 1 − 0,8 × 0,7 = 0,44 < 0,5

    def test_cortar_e_religar(self):
        r = radio()
        r.cortar("no-C")
        self.assertEqual((r.ligado("no-A"), r.ligado("no-C")), (True, False))
        r.cortar("servidor")
        self.assertFalse(any(r.ligado(n) for n in r.nos))
        r.religar("servidor")
        self.assertTrue(all(r.ligado(n) for n in r.nos))

    def test_corte_nao_derruba_o_sem_fio(self):
        r = radio()
        r.cortar("servidor")
        self.assertEqual(destinos(r.entregar([msg(x=6.0, y=20.0)], 0.0)), ["no-A"])

    def test_com_o_corte_nada_passa_do_no_ao_servidor(self):
        """Pronto quando da 4.5, pela simulação: eventos do roteiro cortam aos 2 s e religam aos 4 s."""
        from sim import Simulacao
        roteiro = {"agentes": [{"id": "ped-01", "tipo": "pedestre", "inicio": "escritorio", "tarefas": []}],
                   "eventos": [(2.0, "corta", "servidor"), (4.0, "religa", "servidor")]}
        sim = Simulacao(1, roteiro)
        for no in sim.nos:                                  # cada nó gera um evento por passo
            no.processar = lambda msgs, t, no=no: ([], [{"id_evento": f"{no.id}-{t:.1f}", "ts": t}])
        sim.rodar(6)
        gravados = [ev["ts"] for ev in sim.servidor.eventos]
        self.assertFalse(any(2.0 - 1e-9 <= ts < 4.0 - 1e-9 for ts in gravados))
        self.assertTrue(any(ts < 2.0 for ts in gravados) and any(ts >= 4.0 - 1e-9 for ts in gravados))


if __name__ == "__main__":
    unittest.main()
