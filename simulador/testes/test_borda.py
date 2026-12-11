"""Testes das tarefas 5.2 a 5.7 (nó de borda). Rodar de dentro de simulador/:

    uv run python -m unittest testes.test_borda -v

Pronto quando (plano):
    5.2 um nó alimentado com mensagens feitas à mão sabe em que zona cada tag está
    5.3 invasão e confinado geram os eventos certos; andar rente à zona não gera nenhum
    5.4 SOS, sem_sinal e bateria_baixa disparam uma vez só, na hora certa
    5.5 com a ligação cortada por 60 s, todos os eventos chegam depois, na ordem, sem duplicado
    5.6 enviar a versão 7 e depois a 6 deixa o nó na 7, com a 6 registrada como ignorada
    5.7 uma empilhadeira atravessando de B para C não gera nenhum sem_sinal
    7.2 tudo isso passa também com as mensagens indo pelo Mosquitto:

    docker compose -f ../docker/docker-compose.yml up -d
    RSF_BARRAMENTO=mqtt uv run python -m unittest testes.test_borda -v
"""
import os
import sys
import unittest

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)

from borda import NoBorda, casa  # noqa: E402
from borda import novo_barramento as Barramento  # noqa: E402  (memória ou MQTT, 7.2)
from config import BORDA  # noqa: E402
from planta import Planta  # noqa: E402
from sim import Simulacao, carregar_cenario  # noqa: E402

PLANTA = Planta()
NO_C = {"id": "no-C", "area": "C", "x": 38.8, "y": 12.25}


def msg(id, x, y, destino="no-C", t=0.0, **extra):
    return {"id": id, "tipo": "pedestre", "seq": round(t * 10), "ts": t, "x": x, "y": y,
            "vel": 0.0, "bateria": 90.0, "destino": destino, **extra}


# pontos da área C (ver mapa): zona restrita x 33,5–39,5 e y 1–9,5; confinado x 33,5–39,5 e y 17–24,5
RESTRITA, CONFINADO, CORREDOR = (36.0, 5.0), (36.0, 20.0), (32.8, 12.0)


def passo(no, msgs, t, gravados, ligado=True):
    """Um passo do nó, com o servidor ligado ou não. Devolve os alertas."""
    alertas, eventos = no.processar(msgs, t)
    for ev in eventos:
        if ligado:
            gravados.append(ev)
        no.confirmar(ev, ligado)
    return alertas


def parado(no, id, ponto, de, ate, gravados, **extra):
    """A tag manda uma mensagem por segundo do mesmo ponto, de 'de' até 'ate' segundos."""
    alertas = []
    for t in range(de, ate + 1):
        alertas += passo(no, [msg(id, *ponto, t=float(t), **extra)], float(t), gravados)
    return alertas


def tipos(gravados):
    return [ev["evento"] for ev in gravados]


class TestBarramento(unittest.TestCase):
    def test_curinga_mais(self):
        self.assertTrue(casa("galpao/A/tag/+/posicao", "galpao/A/tag/ped-01/posicao"))
        self.assertFalse(casa("galpao/A/tag/+/posicao", "galpao/B/tag/ped-01/posicao"))
        self.assertFalse(casa("galpao/A/tag/+/posicao", "galpao/A/tag/ped-01"))

    def test_publicar_chama_quem_assinou(self):
        bus, recebidas = Barramento(), []
        bus.assinar("galpao/+/heartbeat", lambda topico, m: recebidas.append((topico, m)))
        bus.publicar("galpao/B/heartbeat", {"ok": 1})
        bus.publicar("galpao/B/evento/sos", {"ok": 2})
        self.assertEqual(recebidas, [("galpao/B/heartbeat", {"ok": 1})])


class TestNoBorda(unittest.TestCase):
    def test_sabe_a_zona_de_cada_tag(self):
        no = NoBorda(NO_C, PLANTA, BORDA)
        no.processar([msg("ped-03", 36.0, 5.0),        # dentro da zona restrita
                      msg("ped-05", 36.0, 20.0),       # dentro do espaço confinado
                      msg("ped-07", 32.8, 12.0)], 1.0)  # na área C, fora das duas
        self.assertIn("restrita", no.tags["ped-03"]["zonas"])
        self.assertIn("confinado", no.tags["ped-05"]["zonas"])
        self.assertNotIn("restrita", no.tags["ped-07"]["zonas"])
        self.assertNotIn("confinado", no.tags["ped-07"]["zonas"])
        self.assertEqual(no.tags["ped-03"]["hora"], 1.0)

    def test_guarda_so_a_ultima_mensagem(self):
        no = NoBorda(NO_C, PLANTA, BORDA)
        no.processar([msg("ped-03", 36.0, 5.0, t=1.0)], 1.0)
        no.processar([msg("ped-03", 36.0, 20.0, t=2.0)], 2.0)
        self.assertEqual(no.tags["ped-03"]["msg"]["ts"], 2.0)
        self.assertIn("confinado", no.tags["ped-03"]["zonas"])

    def test_ignora_mensagem_de_outro_no(self):
        bus = Barramento()
        no_b = NoBorda({"id": "no-B", "area": "B", "x": 22, "y": 12}, PLANTA, BORDA, bus)
        no_c = NoBorda(NO_C, PLANTA, BORDA, bus)
        no_b.processar([msg("ped-01", 20.0, 10.0, destino="no-B")], 1.0)
        no_c.processar([msg("ped-01", 20.0, 10.0, destino="no-B")], 1.0)
        self.assertIn("ped-01", no_b.tags)
        self.assertNotIn("ped-01", no_c.tags)

    def test_evento_no_formato_c5(self):
        bus, publicados = Barramento(), []
        bus.assinar("galpao/C/evento/+", lambda topico, ev: publicados.append(topico))
        no = NoBorda(NO_C, PLANTA, BORDA, bus)
        no.t = 12.4
        ev1 = no.evento("invasao", ["ped-01"], "restrita", "sem permissão para a zona")
        ev2 = no.evento("sos", ["ped-05"])
        self.assertEqual(set(ev1), {"id_evento", "evento", "area", "zona", "ids", "ts", "vel",
                                    "detalhe"})
        self.assertEqual((ev1["id_evento"], ev2["id_evento"]), ("no-C-000001", "no-C-000002"))
        self.assertEqual(publicados, ["galpao/C/evento/invasao", "galpao/C/evento/sos"])


class TestZonas(unittest.TestCase):          # 5.3
    def test_invasao_liga_e_desliga(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        alertas = passo(no, [msg("ped-05", *RESTRITA, t=1.0)], 1.0, gravados)
        self.assertEqual((alertas, gravados), ([], []))          # 1 mensagem só ainda não conta
        alertas = passo(no, [msg("ped-05", *RESTRITA, t=2.0)], 2.0, gravados)
        self.assertEqual(tipos(gravados), ["invasao"])
        self.assertEqual(gravados[0]["zona"], "restrita")
        self.assertEqual(gravados[0]["ids"], ["ped-05"])
        self.assertEqual([(a["alvo"], a["motivo"], a["estado"], a["acao"]) for a in alertas],
                         [("ped-05", "invasao", "ligado", "sinal")])
        alertas = parado(no, "ped-05", CORREDOR, 3, 4, gravados)    # sai da zona
        self.assertEqual([(a["motivo"], a["estado"]) for a in alertas], [("invasao", "desligado")])
        self.assertEqual(tipos(gravados), ["invasao"])

    def test_autorizado_nao_gera_nada(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        self.assertEqual(parado(no, "ped-03", RESTRITA, 1, 10, gravados), [])
        self.assertEqual(gravados, [])

    def test_andar_rente_a_zona_nao_gera_invasao(self):
        """O erro de medição joga a posição para dentro e para fora da zona, alternando."""
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        for t in range(1, 30):
            x = 33.45 if t % 2 else 33.55                       # a parede está em x = 33,5
            passo(no, [msg("ped-05", x, 5.0, t=float(t))], float(t), gravados)
        self.assertEqual(gravados, [])

    def test_confinado_registra_entrada_e_saida(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        parado(no, "ped-03", CONFINADO, 1, 5, gravados)
        parado(no, "ped-03", CORREDOR, 6, 8, gravados)
        self.assertEqual([(ev["evento"], ev["detalhe"], ev["ts"]) for ev in gravados],
                         [("acesso", "entrada", 2.0), ("acesso", "saida", 7.0)])

    def test_confinado_tempo_uma_vez(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        limite = BORDA["tempo_max_confinado_s"]
        parado(no, "ped-03", CONFINADO, 1, limite + 20, gravados)
        tempo = [ev for ev in gravados if ev["evento"] == "confinado_tempo"]
        self.assertEqual(len(tempo), 1)
        self.assertEqual(tempo[0]["ts"], 2.0 + limite + 1)      # entrou aos 2 s (2ª mensagem)

    def test_lotacao_um_evento_com_todos(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        n = BORDA["lotacao_max"] + 1
        for t in (1.0, 2.0):
            passo(no, [msg(f"ped-0{i}", *CONFINADO, t=t) for i in range(1, n + 1)], t, gravados)
        lotacao = [ev for ev in gravados if ev["evento"] == "confinado_lotacao"]
        self.assertEqual(len(lotacao), 1)
        self.assertEqual(len(lotacao[0]["ids"]), n)


class TestFalhas(unittest.TestCase):         # 5.4
    def test_sos_na_hora(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        parado(no, "ped-03", CORREDOR, 1, 3, gravados)
        passo(no, [msg("ped-03", *CORREDOR, t=3.5, sos=True)], 3.5, gravados)
        parado(no, "ped-03", CORREDOR, 4, 6, gravados)
        self.assertEqual([(ev["evento"], ev["ts"]) for ev in gravados], [("sos", 3.5)])

    def test_sem_sinal_uma_vez(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        parado(no, "ped-05", CORREDOR, 1, 1, gravados)
        for k in range(1, 100):                                  # 10 s sem mensagem
            passo(no, [], 1.0 + k * 0.1, gravados)
        self.assertEqual(tipos(gravados), ["sem_sinal"])
        self.assertAlmostEqual(gravados[0]["ts"], 1.0 + BORDA["timeout_tag_s"] + 0.1)

    def test_sem_sinal_no_confinado_e_prioritario(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        parado(no, "ped-03", CONFINADO, 1, 2, gravados)
        passo(no, [], 10.0, gravados)
        sem = [ev for ev in gravados if ev["evento"] == "sem_sinal"][0]
        self.assertEqual(sem["zona"], "confinado")
        self.assertIn("prioritário", sem["detalhe"])

    def test_bateria_baixa_uma_vez(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        parado(no, "ped-05", CORREDOR, 1, 3, gravados, bateria=BORDA["limite_bateria"] + 1)
        parado(no, "ped-05", CORREDOR, 4, 10, gravados, bateria=BORDA["limite_bateria"] - 1)
        self.assertEqual([(ev["evento"], ev["ts"]) for ev in gravados], [("bateria_baixa", 4.0)])


class TestFilaOffline(unittest.TestCase):    # 5.5
    def test_corte_de_60_s(self):
        no, gravados = NoBorda(NO_C, PLANTA, BORDA), []
        t = 0.0
        for k in range(1, 601):                                 # 60 s de corte, passos de 0,1 s
            t = k * 0.1
            sos = k % 100 == 0                                  # um SOS a cada 10 s
            passo(no, [msg("ped-03", *CORREDOR, t=t, sos=sos)], t, gravados, ligado=False)
        self.assertEqual(gravados, [])
        self.assertEqual(len(no.fila), 6)
        passo(no, [msg("ped-03", *CORREDOR, t=t + 0.1)], t + 0.1, gravados)   # religa
        self.assertEqual(no.fila, [])
        ids = [ev["id_evento"] for ev in gravados]
        self.assertEqual(ids, sorted(set(ids)))                 # todos, na ordem, sem duplicado
        self.assertEqual(len(ids), 6)


class TestConfiguracao(unittest.TestCase):   # 5.6
    def test_versao_velha_e_ignorada(self):
        bus = Barramento()
        no = NoBorda(NO_C, PLANTA, BORDA, bus)
        bus.publicar("galpao/config/versao", {"versao": 7, "permissoes": {"ped-05": ["restrita"]},
                                               "limites": {"lotacao_max": 4}})
        bus.publicar("galpao/config/versao", {"versao": 6, "permissoes": {}, "limites": {}})
        self.assertEqual(no.versao, 7)
        self.assertEqual(no.ignoradas, [6])
        self.assertEqual(no.cfg["lotacao_max"], 4)
        gravados = []
        parado(no, "ped-05", RESTRITA, 1, 5, gravados)          # agora ped-05 pode entrar
        self.assertEqual(gravados, [])


class TestHandover(unittest.TestCase):       # 5.7
    def test_empilhadeira_de_b_para_c_sem_sem_sinal(self):
        bus, gravados = Barramento(), []
        no_b = NoBorda({"id": "no-B", "area": "B", "x": 22, "y": 12}, PLANTA, BORDA, bus)
        no_c = NoBorda(NO_C, PLANTA, BORDA, bus)
        for k in range(200):                                    # 20 s, de x = 25 a x = 35
            t = k * 0.1
            x = 25 + t / 2
            m = msg("emp-01", x, 12.0, t=t, destino="no-B" if x < 32 else "no-C", tipo="empilhadeira")
            for no in (no_b, no_c):
                passo(no, [m], t, gravados)
        self.assertNotIn("emp-01", no_b.tags)
        self.assertIn("emp-01", no_c.tags)
        self.assertEqual(gravados, [])

    def test_mensagem_atrasada_para_o_no_antigo_e_ignorada(self):
        bus, gravados = Barramento(), []
        no_b = NoBorda({"id": "no-B", "area": "B", "x": 22, "y": 12}, PLANTA, BORDA, bus)
        no_c = NoBorda(NO_C, PLANTA, BORDA, bus)
        passo(no_b, [msg("ped-01", 31.0, 12.0, destino="no-B", t=1.0)], 1.0, gravados)
        passo(no_c, [msg("ped-01", 33.0, 12.0, destino="no-C", t=2.0)], 2.0, gravados)
        passo(no_b, [msg("ped-01", 31.5, 12.0, destino="no-B", t=1.5)], 2.1, gravados)  # reenvio velho
        self.assertNotIn("ped-01", no_b.tags)
        self.assertIn("ped-01", no_c.tags)


class TestNaSimulacao(unittest.TestCase):
    def test_os_nos_recebem_as_tags_pelo_barramento(self):
        sim = Simulacao(semente=1)
        receberam = set()                               # nós que tiveram tags em algum momento
        for t in range(1, 61):
            sim.rodar(t)
            receberam |= {no.id for no in sim.nos if no.tags}
        self.assertEqual(receberam, {no.id for no in sim.nos}, "algum nó não recebeu nenhuma tag")

    def test_colisao_evitada_chega_ao_servidor(self):
        sim = Simulacao(semente=1, roteiro=carregar_cenario("cruzamento_cego"))
        sim.rodar(20)
        colisoes = [ev for ev in sim.servidor.eventos if ev["evento"] == "colisao"]
        self.assertEqual(len(colisoes), len(sim.colisao.eventos))
        self.assertGreater(len(colisoes), 0)

    def test_dez_minutos_sem_alarme_falso(self):
        """Sem roteiro, ninguém sem permissão entra na zona restrita e nenhuma tag some.
        (colisao vem do decisor da empilhadeira, não das regras do nó)"""
        sim = Simulacao(semente=2)
        sim.rodar(600)
        tipos_gravados = {ev["evento"] for ev in sim.servidor.eventos}
        self.assertEqual(tipos_gravados - {"acesso", "colisao"}, set())


if __name__ == "__main__":
    unittest.main()
