# syntax=docker/dockerfile:1
# Multi-arch (linux/arm64 + linux/amd64); runs as non-root; AKShare optional dep NOT installed by default.
FROM python:3.12-slim AS runtime

ARG INSTALL_AKSHARE=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system app && useradd --system --gid app --home-dir /app app \
    && pip install --upgrade pip

COPY pyproject.toml ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

# Optional real-data adapter: explicitly opt-in at build time, personal research / non-commercial only.
RUN if [ "$INSTALL_AKSHARE" = "true" ]; then \
        pip install --no-cache-dir ".[akshare]"; \
    else \
        pip install --no-cache-dir .; \
    fi \
    && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
