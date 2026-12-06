"""Níveis 1 e 2 funcionando: a planta desenhada no Tiled e as pessoas e empilhadeiras trabalhando.

Rodar:      uv run simulador_2d.py
Teclas:     espaço pausa · 1, 2, 4, 8 velocidade · C mostra/esconde as rotas · ESC sai
Gravar:     uv run simulador_2d.py --segundos 120 --gravar quadros   (salva 1 imagem a cada 0,5 s)
"""
import argparse
import os

from config import AGENTES, CONFIG

DT = CONFIG["dt"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--semente", type=int, default=CONFIG["semente"])
    ap.add_argument("--velocidade", type=float, default=1.0)
    ap.add_argument("--segundos", type=float, default=0, help="para depois de N segundos simulados (0 = não para)")
    ap.add_argument("--gravar", metavar="PASTA", help="salva um quadro PNG a cada 0,5 s simulado, sem abrir janela")
    a = ap.parse_args()
    if a.gravar:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.makedirs(a.gravar, exist_ok=True)

    import pygame                      # depois de escolher o modo de vídeo
    from planta import Planta
    from agentes import criar_agentes
    from tela import Tela

    planta = Planta()                  # nível 1
    mundo = criar_agentes(planta, AGENTES, a.semente)   # nível 2
    tela = Tela(planta)
    relogio = pygame.time.Clock()
    t, passos, acumulado, pausado, vel = 0.0, 0, 0.0, False, a.velocidade

    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_SPACE:
                    pausado = not pausado
                elif ev.key == pygame.K_c:
                    tela.mostrar_rotas = not tela.mostrar_rotas
                elif ev.unicode in "1248" and ev.unicode:
                    vel = float(ev.unicode)

        # o laço do simulador: o sim.py chama cada nível na ordem, um passo de 0,1 s por vez
        if a.gravar:
            n = round(0.5 / DT)
        else:
            acumulado += relogio.tick(60) / 1000 * vel * (not pausado)
            n = int(acumulado / DT)
            acumulado -= n * DT
        for _ in range(n):
            for ag in mundo:
                ag.passo(DT)
            t += DT
            passos += 1

        tela.desenha(mundo, t, vel, pausado)
        if a.gravar:
            pygame.image.save(tela.tela, os.path.join(a.gravar, f"q{passos:06d}.png"))
        else:
            pygame.display.flip()
        if a.segundos and t >= a.segundos - 1e-9:
            pygame.quit()
            return


if __name__ == "__main__":
    main()
