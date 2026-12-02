# ================================================================
# Dockerfile - AI Repository Doctor Backend
# Multi-stage, production-ready, secure Python container
# ================================================================

# --- Build stage: Compile wheels and dependencies ---
FROM python:3.12-slim-bookworm AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install build tools and git for GitPython
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --upgrade pip setuptools wheel && \
    pip wheel --wheel-dir /build/wheels -r requirements.txt


# --- Final runtime stage ---
FROM python:3.12-slim-bookworm AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    DATA_DIR=/app/data \
    PORT=8000

# Install runtime dependencies (git is required for GitPython repository inspection)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root system user and group
RUN groupadd --system --gid 1001 doctor && \
    useradd --system --uid 1001 --gid doctor --create-home --home-dir /home/doctor doctor

# Copy pre-built wheels from builder
COPY --from=builder /build/wheels /wheels
RUN pip install --no-cache /wheels/* && rm -rf /wheels

# Create required directories with proper permissions
RUN mkdir -p /app/data/repositories /app/data/uploads /app/data/vectorstore /app/reports && \
    chown -R doctor:doctor /app

# Copy application source code and demo seed repository
COPY --chown=doctor:doctor app/ /app/app/
COPY --chown=doctor:doctor pytest.ini /app/
COPY --chown=doctor:doctor .env.example /app/
COPY --chown=doctor:doctor data/sample-ecommerce-repo.zip /app/seed/sample-ecommerce-repo.zip

# Switch to non-root user
USER doctor

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["sh", "-c", "python -m uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
