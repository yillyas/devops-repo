# Stage 1: Build wheels / dependencies with compiler tools
FROM python:3.12-slim AS builder

WORKDIR /build
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    default-libmysqlclient-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip wheel --wheel-dir /wheels -r requirements.txt

# Stage 2: Minimal runtime image for OpsLedger
FROM python:3.12-slim AS runtime

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libmariadb3 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /wheels /wheels
COPY requirements.txt .
RUN pip install --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

ARG APP_VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=${APP_VERSION} \
    GIT_SHA=${GIT_SHA}

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin opsledger
COPY --chown=opsledger:opsledger main.py db.py models.py schemas.py metrics.py ./opsledger/
# Turn ./opsledger into a regular package (not a namespace package) so relative
# imports in main.py/models.py work and alembic/env.py ("from opsledger import ...")
# resolves without restructuring src/opsledger/ on disk.
RUN touch ./opsledger/__init__.py && chown opsledger:opsledger ./opsledger/__init__.py
COPY --chown=opsledger:opsledger templates ./templates
COPY --chown=opsledger:opsledger alembic.ini ./alembic.ini
COPY --chown=opsledger:opsledger alembic ./alembic

USER 10001
EXPOSE 8000

CMD ["uvicorn", "opsledger.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]