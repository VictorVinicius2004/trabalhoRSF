# Simulador do galpão (Parte 4 · Redes sem Fio)

Simulador da fase 3 do trabalho: empilhadeiras, pedestres com tags UWB, rádio, nós de borda e
servidor, construído de baixo para cima em 8 níveis. O plano de tarefas e o guia de implementação
explicam cada nível e os contratos C1 a C8.

![Simulador rodando](imagens/simulador_niveis_1_2.gif)

## Preparar a máquina

1. Instale o [uv](https://docs.astral.sh/uv/) (no Arch: `sudo pacman -S uv`).
2. Clone e instale as dependências, nas versões exatas do `uv.lock`:

```bash
git clone https://github.com/VictorVinicius2004/trabalhoRSF.git
cd trabalhoRSF/simulador
uv sync
```

3. Rode a janela:

```bash
uv run simulador_2d.py
```

Teclas: espaço pausa, 1 2 4 8 mudam a velocidade, C mostra ou esconde as rotas, ESC sai.

## Como a dupla trabalha

- Cada tarefa do plano vira um branch com o código dela: `0.3-roteiro`, `3.1-medir`, `4.1-perda`.
- Pronta a tarefa, abre-se um pull request para o `main`. O outro revisa antes de juntar.
- Ninguém faz commit direto no `main`.

```bash
git switch main && git pull           # parte sempre do main atualizado
git switch -c 3.1-medir               # branch da tarefa
# ... trabalho ...
git push -u origin 3.1-medir          # depois abre o PR no GitHub
```

## Regras da dupla

1. **Cada arquivo tem um dono por vez**: quem está com a tarefa dele no quadro.
2. **Contrato só muda combinado.** Acrescentar um campo numa mensagem pode. Renomear ou remover
   precisa avisar o outro antes.
3. **Todo valor que outra parte vai decidir fica no `config.py`**, nunca escrito no meio do código.
4. **A posição real fica isolada.** Só os níveis 2 e 3, a tela e as métricas leem `agente.x` e
   `agente.y`. Se a borda lesse a posição real, a perda de pacotes nunca atrapalharia a decisão e
   o teste 5 daria um resultado falso.
