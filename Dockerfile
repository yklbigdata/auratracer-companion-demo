# syntax=docker/dockerfile:1
# AuraTracer Companion («伴读») production image — 2 vCPU / 2 GB RAM ECS ready.
# Single uvicorn worker keeps RSS bounded (live measured ~622-633 MiB on 1.7 GiB ECS) while async FastAPI
# serves concurrent judges smoothly.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid appuser --create-home --shell /usr/sbin/nologin appuser

# Copy project metadata + package source first for build caching.
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
# Only public seed / eval / sample OPML data; never copy data/runtime or *.db.
COPY data/seed_events.json data/eval_dataset.json data/eval_report.json data/sample_feeds.opml ./data/

RUN pip install --upgrade pip \
    && pip install --no-cache-dir -e . \
    && mkdir -p /app/data/runtime \
    && chown -R appuser:appuser /app

ENV COMPANION_REPO_ROOT=/app \
    COMPANION_DATA_DIR=/app/data/runtime \
    COMPANION_MEMORY_DB=/app/data/runtime/companion_memory.db \
    COMPANION_SEED_PATH=/app/data/seed_events.json

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "auratracer_companion.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
