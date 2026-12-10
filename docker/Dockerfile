# 7.3: a mesma imagem para os três nós e para o servidor. As bibliotecas entram com
# uv sync --frozen, exatamente as versões do uv.lock, como nos computadores do grupo.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app
COPY simulador/pyproject.toml simulador/uv.lock ./
RUN uv sync --frozen --no-install-project
COPY simulador/ ./
