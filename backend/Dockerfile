FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-docker-cpu.txt /tmp/
RUN python -m pip install --upgrade pip && \
    python -m pip install -r /tmp/requirements-docker-cpu.txt

COPY requirements.txt /tmp/
RUN python -m pip install -r /tmp/requirements.txt && \
    python -m pip check && \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -c "import torch; from sentence_transformers import SentenceTransformer; assert torch.version.cuda is None; assert torch.tensor([2, 3]).sum().item() == 5"

FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade zlib1g openssl libssl3t64 libzstd1 libc6 libc-bin && rm -rf /var/lib/apt/lists/*

RUN groupadd --system app && useradd --system --gid app --create-home --home-dir /home/app app

# COPY merges directories; clear base-image package metadata before copying the
# verified builder environment so obsolete pip metadata cannot survive the merge.
RUN rm -rf /usr/local/lib/python3.12/site-packages/*
COPY --from=builder /usr/local /usr/local
COPY backend /app/backend
COPY config /app/config
COPY README.md /app/README.md

RUN chown -R app:app /app

USER app

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz').read()" || exit 1

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8080"]
