#!/usr/bin/env sh
set -eu

ALEMBIC_CFG="alembic.ini"
if [ "${ENVIRONMENT:-development}" = "production" ] || [ "${ENVIRONMENT:-development}" = "staging" ]; then
  ALEMBIC_CFG="alembic.prod.ini"
fi

echo "Running Alembic migrations using ${ALEMBIC_CFG}..."
alembic -c "${ALEMBIC_CFG}" upgrade head

echo "Starting Uvicorn on port ${PORT:-8000}..."
exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
