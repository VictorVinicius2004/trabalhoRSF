"""Testes da tarefa 5.1 (decisor de colisão P2P). Rodar de dentro de simulador/:

    uv run python -m unittest testes.test_colisao -v

Pronto quando (plano): com mensagens feitas à mão, um cruzamento gera alerta, uma rota paralela
a 3 m não gera, e cada decisão leva menos de 1 ms.
"""
import math
import os
import statistics
import sys
import unittest

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)

from colisao import Colisao, menor_distancia  # noqa: E402
from metricas import folga  # noqa: E402
from config import COLISAO, METRICAS  # noqa: E402
from sim import Simulacao, carregar_cenario  # noqa: E402

DT = 0.1
CAMPOS_C4 = {"tipo", "estado", "alvo", "com", "motivo", "acao", "origem", "ts"}


def msg(id, tipo, t, x, y, destino="emp-01"):
    return {"id": id, "tipo": tipo, "seq": round(t * 10), "ts": round(t, 6), "x": x, "y": y,
            "vel": 0.0, "bateria": 90.0, "destino": destino}


def rodar(trajetorias, segundos, col=None):
    """trajetorias: {id: (tipo, função t -> (x, y))}. Todas as tags mandam a 10 Hz para emp-01.
    Devolve (colisao, [(t, alerta), ...])."""
    col = col or Colisao(COLISAO)
    saida = []
    for k in range(round(segundos / DT)):
        t = k * DT
        msgs = [msg(id, tipo, t, *f(t)) for id, (tipo, f) in trajetorias.items()]
        saida += [(t, a) for a in col.decidir(msgs, t)]
    return col, saida


def reta(x0, y0, vx, vy, parte=0.0):
    return lambda t: (x0 + vx * max(0.0, t - parte), y0 + vy * max(0.0, t - parte))


class TestPrevisao(unittest.TestCase):
    def test_menor_distancia(self):
        # vindo de frente a 10 m, 2 m/s: em 3 s chega a 4 m; em 5 s se encontra
        self.assertAlmostEqual(menor_distancia(10, 0, -2, 0, 3), 4.0)
        self.assertAlmostEqual(menor_distancia(10, 0, -2, 0, 6), 0.0)
        # se afastando: a menor é a de agora
        self.assertAlmostEqual(menor_distancia(3, 0, 1, 0, 3), 3.0)
        # parados
        self.assertAlmostEqual(menor_distancia(0, 3, 0, 0, 3), 3.0)
        # passando de lado a 3 m
        self.assertAlmostEqual(menor_distancia(5, 3, -2.5, 0, 3), 3.0)


class TestDecisor(unittest.TestCase):
    def test_cruzamento_gera_alerta(self):
        """Empilhadeira a 2,5 m/s para a direita e pedestre descendo, os dois chegando juntos ao
        (10, 0) em t = 4 s. O alerta liga antes e manda frear e sinal."""
        col, saida = rodar({"emp-01": ("empilhadeira", reta(0, 0, 2.5, 0)),
                            "ped-01": ("pedestre", reta(10, 5.2, 0, -1.3))}, 6)
        ligados = [(t, a) for t, a in saida if a["estado"] == "ligado"]
        self.assertTrue(ligados, "cruzamento sem alerta")
        t0 = ligados[0][0]
        self.assertLess(t0, 4.0 - 1.0, "alerta tarde demais para frear")
        por_alvo = {a["alvo"]: a for t, a in ligados if t == t0}
        self.assertEqual(set(por_alvo), {"emp-01", "ped-01"})
        self.assertEqual(por_alvo["emp-01"]["acao"], "frear")
        self.assertEqual(por_alvo["ped-01"]["acao"], "sinal")
        for a in por_alvo.values():
            self.assertEqual(set(a), CAMPOS_C4)
            self.assertEqual(a["motivo"], "colisao")
            self.assertEqual(a["origem"], "emp-01")
        self.assertEqual(por_alvo["emp-01"]["com"], ["ped-01"])
        # 4: um evento "colisao" para o nó registrar
        self.assertEqual(len(col.eventos), 1)
        self.assertEqual(col.eventos[0]["evento"], "colisao")
        self.assertEqual(col.eventos[0]["ids"], ["emp-01", "ped-01"])

    def test_rota_paralela_a_3m_nao_alerta(self):
        """Pedestre na passarela e empilhadeira no corredor, lado a lado a 3 m, nos dois sentidos."""
        for vped in (1.3, -1.3):
            col, saida = rodar({"emp-01": ("empilhadeira", reta(0, 0, 2.5, 0)),
                                "ped-01": ("pedestre", reta(15, 3.0, vped, 0))}, 15)
            self.assertEqual(saida, [], f"falso alarme com pedestre a {vped} m/s")

    def test_parados_perto_nao_alertam(self):
        """Empilhadeira parada a 1,8 m de um pedestre parado: nada vai colidir. Sem isso, depois
        do freio os dois ficariam presos no alerta para sempre."""
        _, saida = rodar({"emp-01": ("empilhadeira", reta(0, 0, 0, 0)),
                          "ped-01": ("pedestre", reta(1.8, 0, 0, 0))}, 10)
        self.assertEqual(saida, [])

    def test_alerta_segura_e_desliga(self):
        """Chega perto e depois para: o alerta fica ligado pelo menos segura_alerta_s depois do
        último risco, desliga para os dois e não liga de novo."""
        def emp(t):                       # anda até t = 2 s e para em 5 m
            return (min(t, 2.0) * 2.5, 0.0)
        col, saida = rodar({"emp-01": ("empilhadeira", emp),
                            "ped-01": ("pedestre", reta(6.5, 0, 0, 0))}, 10)
        ligou = [t for t, a in saida if a["estado"] == "ligado" and a["alvo"] == "emp-01"]
        desligou = [t for t, a in saida if a["estado"] == "desligado" and a["alvo"] == "emp-01"]
        self.assertEqual(len(ligou), 1)
        self.assertEqual(len(desligou), 1)
        self.assertGreaterEqual(desligou[0] - ligou[0], COLISAO["segura_alerta_s"] - 1e-9)
        self.assertIn("ped-01", {a["alvo"] for t, a in saida if a["estado"] == "desligado"})
        self.assertEqual(col._pares, {}, "o par devia ser esquecido depois dos reforços")

    def test_reforca_sinal_do_pedestre(self):
        """Enquanto o risco dura, o sinal do pedestre é repetido a cada segura_alerta_s
        (pode se perder no rádio); o freio da empilhadeira é local e não precisa."""
        col = Colisao(COLISAO)
        col._pares[("emp-01", "ped-01")] = {"ligado": True, "ultimo_risco": 0.0,
                                            "reforco": 0.0, "reforcos": 0}
        col._tipo["ped-01"] = "pedestre"
        saida = []
        for k in range(5):                 # risco contínuo de 0 a 0,4 s e de novo em 1 s
            saida += col._par("emp-01", "ped-01", 1.0, k * DT)
        saida += col._par("emp-01", "ped-01", 1.0, 1.0)
        self.assertEqual([(a["alvo"], a["estado"]) for a in saida], [("ped-01", "ligado")])

    def test_so_usa_mensagens_da_propria_empilhadeira(self):
        """O rádio entrega cópias para os nós (no-A...) e para cada empilhadeira. O decisor de
        emp-01 não pode usar o que foi para no-A nem para emp-02."""
        col = Colisao(COLISAO)
        for k in range(40):
            t = k * DT
            msgs = [msg("emp-01", "empilhadeira", t, 2.5 * t, 0),
                    msg("ped-01", "pedestre", t, 10, 5.2 - 1.3 * t, destino="no-A"),
                    msg("emp-02", "empilhadeira", t, 50, 50, destino="emp-02")]
            self.assertEqual(col.decidir(msgs, t), [])
        self.assertNotIn("ped-01", col._hist["emp-01"])

    def test_mensagem_atrasada_nao_baguncar_a_janela(self):
        col = Colisao(COLISAO)
        col.decidir([msg("emp-01", "empilhadeira", 1.0, 1, 0)], 1.0)
        col.decidir([msg("emp-01", "empilhadeira", 0.9, 0, 0)], 1.0)
        self.assertEqual([m["ts"] for m in col._hist["emp-01"]["emp-01"]], [1.0])

    def test_tag_lenta_e_levada_ate_agora(self):
        """Última mensagem de 1 s atrás: a posição usada é a projetada para agora."""
        col = Colisao(COLISAO)
        for t in (0.0, 1.0):
            col.decidir([msg("emp-01", "empilhadeira", t, 0, 5),
                         msg("ped-01", "pedestre", t, 1.0 * t, 0)], t)
        col.decidir([msg("emp-01", "empilhadeira", 2.0, 0, 5)], 2.0)
        x, y, vx, vy = col.estado("emp-01", "ped-01", 2.0)
        self.assertAlmostEqual(x, 2.0)
        self.assertAlmostEqual(vx, 1.0)

    def test_decisao_leva_menos_de_1ms(self):
        """Uma empilhadeira ouvindo 10 tags a 10 Hz (pior caso do galpão: 3 empilhadeiras e
        8 pessoas, todas perto). Mediana e 95% das decisões abaixo de 1 ms."""
        traj = {"emp-01": ("empilhadeira", reta(0, 0, 2.5, 0))}
        for i in range(10):
            traj[f"ped-{i:02d}"] = ("pedestre", reta(5 + i, 8 - i, 0, -1.3))
        col, _ = rodar(traj, 30)
        tempos = sorted(col.tempos_ms)
        self.assertEqual(len(tempos), 300)
        self.assertLess(statistics.median(tempos), 1.0)
        self.assertLess(tempos[int(0.95 * len(tempos))], 1.0)


class TestIncerteza(unittest.TestCase):
    """O decisor só conta como aproximação o que passa da incerteza da velocidade (RF04)."""

    @staticmethod
    def pontos(n, vx=1.0, ruido=0.0, semente=1, dt=0.1):
        import random
        r = random.Random(semente)
        return [{"ts": k * dt, "x": vx * k * dt + r.gauss(0, ruido), "y": r.gauss(0, ruido)} for k in range(n)]

    def test_reta_limpa_tem_desvio_zero(self):
        from colisao import _velocidade_e_desvio
        vx, vy, desvio = _velocidade_e_desvio(self.pontos(20))
        self.assertAlmostEqual(vx, 1.0)
        self.assertAlmostEqual(desvio, 0.0)

    def test_poucos_pontos_tem_desvio_maior(self):
        from colisao import _velocidade_e_desvio
        poucos = [_velocidade_e_desvio(self.pontos(6, ruido=0.15, semente=s))[2] for s in range(1, 30)]
        muitos = [_velocidade_e_desvio(self.pontos(20, ruido=0.15, semente=s))[2] for s in range(1, 30)]
        self.assertGreater(sum(poucos) / len(poucos), 3 * sum(muitos) / len(muitos))

    def test_rota_paralela_sem_falso_alarme(self):
        """O teste 2 inteiro, em 10 sementes: nenhum alerta de colisão."""
        from cenarios import teste2_paralelo as T
        for semente in range(1, 11):
            sim = Simulacao(semente, T.ROTEIRO)
            sim.rodar(T.DURACAO_S)
            self.assertEqual(sim.colisao.ligados, [], f"semente {semente}")


class TestCruzamentoCego(unittest.TestCase):
    """O roteiro cruzamento_cego (base dos testes 1 e 5) pela simulação inteira, com rádio."""

    def menor_folga_real(self, semente, ligado=True):
        """Menor folga entre o pedestre e o corpo da empilhadeira (negativa = colisão)."""
        sim = Simulacao(semente, carregar_cenario("cruzamento_cego"))
        if not ligado:
            sim.colisao.decidir = lambda msgs, t: []
        emp, ped = sim.mundo
        menor = math.inf
        while sim.t < 35:
            sim.passo()
            menor = min(menor, folga(emp, ped, METRICAS))
        return menor, sim

    def test_sem_o_decisor_colide(self):
        menor, _ = self.menor_folga_real(1, ligado=False)
        self.assertLess(menor, 0)

    def test_com_o_decisor_nao_colide(self):
        for semente in (1, 2, 3):
            menor, sim = self.menor_folga_real(semente)
            self.assertGreater(menor, 0, f"semente {semente}")
            self.assertTrue(sim.colisao.ligados, f"semente {semente}: sem alerta")
            # ninguém fica parado para sempre: os dois terminam o roteiro
            self.assertEqual(sim.mundo[0].estado, "fim do roteiro")


if __name__ == "__main__":
    unittest.main()
