"""Tarefa 8.4 — roda cada teste com as sementes 1 a 50, em cada variação, sem janela.

Rodar de dentro de simulador/:
    uv run testes/rodar_lote.py                  todos os testes
    uv run testes/rodar_lote.py teste1 teste5    só esses
    uv run testes/rodar_lote.py teste1 --sem-sistema    a prova de que o cenário é perigoso
    uv run testes/rodar_lote.py teste1 --sementes 5     menos sementes, para conferir rápido

Cada teste é um arquivo cenarios/<teste>_*.py com ROTEIRO, DURACAO_S e, se quiser, VARIACOES
(ex. {"perda_extra": [0, 0.1, 0.3, 0.5]}). Sai uma linha C8 por execução em
resultados/<teste>.csv (ou <teste>_sem_sistema.csv). Uma semente por núcleo do processador.
Rodar de novo dá as mesmas linhas, menos latencia_max_ms, que é tempo real de processamento.
"""
import argparse
import glob
import importlib
import os
import sys
from multiprocessing import Pool

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)
os.chdir(PASTA)                     # o mapa e os cenários são lidos a partir de simulador/

from metricas import gravar_linhas  # noqa: E402
from sim import Simulacao  # noqa: E402


def modulo(teste):
    """teste1 -> o módulo de cenarios/teste1_cruzamento.py"""
    arquivos = glob.glob(f"cenarios/{teste}_*.py")
    if len(arquivos) != 1:
        sys.exit(f"não achei um cenarios/{teste}_*.py só (achei {arquivos})")
    return importlib.import_module("cenarios." + os.path.basename(arquivos[0])[:-3])


def execucoes(teste, sementes, sistema):
    """Cada execução: (teste, semente, nome da variação, parâmetros extras da Simulacao)."""
    variacoes = getattr(modulo(teste), "VARIACOES", {})
    lista = [("", {})]
    for param, valores in variacoes.items():
        lista = [(f"{param}={v}", {param: v}) for v in valores]
    return [(teste, s, nome, {**extra, "sistema": sistema})
            for nome, extra in lista for s in range(1, sementes + 1)]


def rodar(execucao):
    teste, semente, variacao, extra = execucao
    mod = modulo(teste)
    sim = Simulacao(semente, mod.ROTEIRO, **extra)
    sim.rodar(mod.DURACAO_S)
    return sim.metricas.linha(teste, variacao)


def main():
    ap = argparse.ArgumentParser(description="Roda os testes com várias sementes e grava os CSVs.")
    ap.add_argument("testes", nargs="*", help="ex. teste1 teste5 (padrão: todos)")
    ap.add_argument("--sementes", type=int, default=50)
    ap.add_argument("--sem-sistema", action="store_true", help="nenhum alerta chega aos atuadores")
    a = ap.parse_args()
    testes = a.testes or sorted({os.path.basename(f).split("_")[0] for f in glob.glob("cenarios/teste*_*.py")})
    with Pool() as pool:
        for teste in testes:
            lista = execucoes(teste, a.sementes, not a.sem_sistema)
            linhas = pool.map(rodar, lista)          # devolve na mesma ordem da lista
            nome = f"{teste}_sem_sistema" if a.sem_sistema else teste
            gravar_linhas(f"resultados/{nome}.csv", linhas)
            colisoes = sum(l["colisao"] for l in linhas)
            print(f"{nome}: {len(linhas)} execuções, {colisoes} com colisão -> resultados/{nome}.csv")


if __name__ == "__main__":
    main()
