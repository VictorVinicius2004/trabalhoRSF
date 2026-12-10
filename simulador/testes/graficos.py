"""Tarefa 8.5 — tabela final e gráficos, a partir dos CSVs do lote (8.4).

Rodar de dentro de simulador/, depois do rodar_lote.py:
    uv run testes/graficos.py

Gera em resultados/:
    tabela.csv            uma linha por teste e variação: execuções, quantas passaram, média e pior caso
    teste1_atraso.png     distribuição do tempo entre o risco surgir e o alerta (teste 1)
    teste5_perda.png      taxa de detecção e menor distância por perda de pacote (teste 5)
"""
import glob
import os

import matplotlib
matplotlib.use("Agg")                       # só gera arquivos, sem abrir janela
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(PASTA)

# quando uma execução passa, por teste (proposta; a Parte 3 confirma os limites)
PASSA = {
    "teste1": lambda d: (d.alertou == 1) & (d.colisao == 0) & (d.atraso_alerta_s < 1.0),
    "teste2": lambda d: d.falsos_alarmes == 0,
    "teste3": lambda d: d.eventos_no_banco == d.eventos_gerados,
    "teste4": lambda d: (d.colisao == 0) & (d.eventos_no_banco == d.eventos_gerados),
    "teste5": lambda d: d.colisao == 0,
}


def tabela(arquivo):
    d = pd.read_csv(arquivo, dtype={"variacao": str})
    d["variacao"] = d.variacao.fillna("")
    nome = os.path.basename(arquivo)[:-4]
    d["passou"] = PASSA[d.teste.iloc[0]](d)
    linhas = []
    for variacao, g in d.groupby("variacao", sort=False):
        linhas.append({
            "teste": nome,
            "variacao": variacao,
            "execucoes": len(g),
            "passaram": int(g.passou.sum()),
            "colisoes": int(g.colisao.sum()),
            "com_alerta_pct": round(100 * g.alertou.mean(), 1),
            "atraso_medio_s": round(g.atraso_alerta_s.mean(), 2),
            "atraso_pior_s": round(g.atraso_alerta_s.max(), 2),
            "menor_dist_media_m": round(g.menor_dist_real_m.mean(), 2),
            "menor_dist_pior_m": round(g.menor_dist_real_m.min(), 2),
            "falsos_alarmes": int(g.falsos_alarmes.sum()),
            "perda_pacotes_pct": round(100 * g.pacotes_perdidos.sum() / g.pacotes_enviados.sum(), 1),
            # sem nenhum evento gerado (ex. teste 2) não há o que medir: célula vazia, não 0%
            "eventos_no_banco_pct": (round(100 * g.eventos_no_banco.sum() / g.eventos_gerados.sum(), 1)
                                     if g.eventos_gerados.sum() else None),
            "latencia_pior_ms": round(g.latencia_max_ms.max(), 3),
        })
    return linhas


def grafico_teste1():
    d = pd.read_csv("resultados/teste1.csv")
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.hist(d.atraso_alerta_s.dropna(), bins=[i / 10 for i in range(0, 21)], color="#4C72B0", edgecolor="white")
    ax.axvline(1.0, color="#C44E52", linestyle="--", label="limite: 1 s (RNF01)")
    ax.set_xlabel("tempo entre o risco real surgir e o alerta (s)")
    ax.set_ylabel("execuções")
    ax.set_title(f"Teste 1 · tempo até o alerta ({len(d)} sementes)")
    ax.legend()
    fig.tight_layout()
    fig.savefig("resultados/teste1_atraso.png", dpi=150)


def grafico_teste5():
    d = pd.read_csv("resultados/teste5.csv")
    g = d.groupby("perda_pacote")
    perdas = [100 * p for p in g.groups]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    a1.plot(perdas, 100 * g.alertou.mean(), "o-", color="#4C72B0", label="com alerta")
    a1.plot(perdas, 100 * (1 - g.colisao.mean()), "s--", color="#55A868", label="sem colisão")
    a1.set_ylim(0, 105)
    a1.set_xlabel("perda extra de pacotes (%)")
    a1.set_ylabel("execuções (%)")
    a1.set_title("Taxa de detecção")
    a1.legend()
    a2.plot(perdas, g.menor_dist_real_m.mean(), "o-", color="#4C72B0", label="média")
    a2.plot(perdas, g.menor_dist_real_m.min(), "v--", color="#C44E52", label="pior caso")
    a2.axhline(1.5, color="gray", linestyle=":", label="colisão (1,5 m)")
    a2.set_xlabel("perda extra de pacotes (%)")
    a2.set_ylabel("menor distância real (m)")
    a2.set_title("Menor distância empilhadeira–pedestre")
    a2.legend()
    fig.tight_layout()
    fig.savefig("resultados/teste5_perda.png", dpi=150)


def main():
    arquivos = sorted(glob.glob("resultados/teste*.csv"))
    if not arquivos:
        raise SystemExit("nenhum CSV em resultados/: rode antes  uv run testes/rodar_lote.py")
    t = pd.DataFrame([linha for a in arquivos for linha in tabela(a)])
    t.to_csv("resultados/tabela.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", None):
        print(t.to_string(index=False))
    if os.path.exists("resultados/teste1.csv"):
        grafico_teste1()
    if os.path.exists("resultados/teste5.csv"):
        grafico_teste5()
    print("\ntabela e figuras em resultados/")


if __name__ == "__main__":
    main()
