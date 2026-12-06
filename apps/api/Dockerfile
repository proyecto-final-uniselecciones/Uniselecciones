FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

COPY apps/api/pyproject.toml apps/api/README.md ./
COPY apps/api/src ./src

RUN pip install --no-cache-dir . \
    && useradd --system --uid 10001 --create-home api

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "uniselecciones_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
