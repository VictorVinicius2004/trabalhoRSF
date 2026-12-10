"""Janela do simulador: desenha uma Simulacao (sim.py) rodando.

A janela não tem lógica própria. Quem anda, mede, transmite e decide é a Simulacao; aqui só se
controla o tempo e se desenha. Por isso a janela e o sim.py sem janela chegam ao mesmo estado
com a mesma semente.

Rodar:      uv run simulador_2d.py
Roteiro:    uv run simulador_2d.py --cenario cruzamento_cego      (roteiro fixo de cenarios/)
Teclas:     espaço pausa · 1, 2, 4, 8 velocidade · C mostra/esconde as rotas · ESC sai
            clique escolhe um pedestre · S aperta o SOS dele · P dá/tira a permissão da zona restrita
            D derruba/religa o servidor (corta o cabo de todos os nós) · R mostra/esconde o rádio
            L troca o painel de nós e eventos pela legenda · M liga/desliga o som dos alertas
Gravar:     uv run simulador_2d.py --segundos 120 --gravar quadros   (salva 1 imagem a cada 0,5 s)
"""
import argparse
import os

from config import CONFIG


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--semente", type=int, default=CONFIG["semente"])
    ap.add_argument("--cenario", help="roteiro fixo de cenarios/, ex. cruzamento_cego")
    ap.add_argument("--sem-sistema", action="store_true", help="nenhum alerta chega aos atuadores")
    ap.add_argument("--perda-extra", type=float, help="perda extra do rádio, ex. 0.3 (teste 5)")
    ap.add_argument("--sem-som", action="store_true", help="não toca o som dos alertas")
    ap.add_argument("--velocidade", type=float, default=1.0)
    ap.add_argument("--segundos", type=float, default=0, help="para depois de N segundos simulados (0 = não para)")
    ap.add_argument("--gravar", metavar="PASTA", help="salva um quadro PNG a cada 0,5 s simulado, sem abrir janela")
    a = ap.parse_args()
    if a.gravar:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.makedirs(a.gravar, exist_ok=True)

    import pygame                      # depois de escolher o modo de vídeo
    from sim import Simulacao, carregar_cenario
    from som import Som
    from tela import Tela

    sim = Simulacao(a.semente, carregar_cenario(a.cenario) if a.cenario else None,
                    sistema=not a.sem_sistema, perda_extra=a.perda_extra)
    tela = Tela(sim.planta)
    tela.radio = sim.radio
    tela.servidor = sim.servidor           # 6.4: nós e eventos no painel
    som = Som() if a.gravar or a.sem_som else Som.com_pygame()   # o buzzer dos alertas
    relogio = pygame.time.Clock()
    acumulado, pausado, vel = 0.0, False, a.velocidade

    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                tela.escolhe(sim.mundo, *ev.pos)
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_s and tela.selecionado:
                    sim.sensores.apertar_sos(tela.selecionado)
                elif ev.key == pygame.K_p and tela.selecionado:      # 6.2: muda a configuração
                    sim.servidor.alternar_permissao(tela.selecionado, "restrita", "tecla P", sim.t)
                elif ev.key == pygame.K_r:
                    tela.mostrar_radio = not tela.mostrar_radio
                elif ev.key == pygame.K_d:
                    (sim.radio.religar if sim.radio.cortados else sim.radio.cortar)("servidor")
                elif ev.key == pygame.K_SPACE:
                    pausado = not pausado
                elif ev.key == pygame.K_m:
                    som.mudo = not som.mudo
                elif ev.key == pygame.K_l:
                    tela.mostrar_legenda = not tela.mostrar_legenda
                elif ev.key == pygame.K_c:
                    tela.mostrar_rotas = not tela.mostrar_rotas
                elif ev.unicode in "1248" and ev.unicode:
                    vel = float(ev.unicode)

        # quantos passos de 0,1 s cabem no tempo que passou (ou 0,5 s por quadro ao gravar)
        if a.gravar:
            n = round(0.5 / sim.dt)
        else:
            acumulado += relogio.tick(60) / 1000 * vel * (not pausado)
            n = int(acumulado / sim.dt)
            acumulado -= n * sim.dt
        if a.segundos:
            n = min(n, round(a.segundos / sim.dt) - sim.passos)
        for _ in range(n):
            sim.passo()
        som.atualizar(sim.mundo, sim.t)

        tela.desenha(sim.mundo, sim.t, vel, pausado)
        if a.gravar:
            pygame.image.save(tela.tela, os.path.join(a.gravar, f"q{sim.passos:06d}.png"))
        else:
            pygame.display.flip()
        if a.segundos and sim.t >= a.segundos - 1e-9:
            print(f"semente {a.semente} · {sim.t:.1f} s · assinatura {sim.assinatura()}")
            pygame.quit()
            return


if __name__ == "__main__":
    main()
