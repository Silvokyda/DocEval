# Build from the repository root: docker build -f infrastructure/api.Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/apps/api

COPY apps/api/pyproject.toml apps/api/requirements.lock ./
COPY apps/api/doceval ./doceval
RUN pip install -c requirements.lock -e .

COPY apps/api/alembic.ini ./
COPY apps/api/migrations ./migrations
COPY datasets /app/datasets

RUN useradd --create-home app && mkdir -p /data && chown app /data
USER app
ENV STORAGE_DIR=/data
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]

# One process only: background jobs and rate limits live in it.
CMD ["sh", "-c", "doceval migrate && exec doceval serve --host 0.0.0.0 --port 8000"]
