FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/apps/api/src

WORKDIR /app

COPY apps/api/pyproject.toml apps/api/README.md ./apps/api/
COPY apps/api/src ./apps/api/src

RUN python -m pip install --no-cache-dir ./apps/api

USER 10001:10001

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "uniselecciones_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
