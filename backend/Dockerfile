FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN groupadd --system appgroup && useradd --system --gid appgroup appuser

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY alembic.ini alembic.prod.ini main.py entrypoint.sh ./
COPY src ./src
COPY scripts ./scripts

RUN chmod +x /app/entrypoint.sh && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

CMD ["./entrypoint.sh"]
