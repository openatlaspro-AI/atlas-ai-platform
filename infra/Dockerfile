# Atlas AI Platform — gateway image.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ATLAS_LLM_PROVIDER=stub

WORKDIR /app

# Install deps first for layer caching.
COPY pyproject.toml README.md ./
COPY atlas ./atlas
RUN pip install --upgrade pip && pip install -e .

# Ship the small synthetic data + docs so the slice runs out of the box.
COPY data ./data
COPY eval ./eval
COPY scripts ./scripts

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"

CMD ["uvicorn", "atlas.apps.gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
