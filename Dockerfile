# Multi-stage build for Discord Music Bot (Python 3.11 + uv + ffmpeg + libopus0)
FROM ghcr.io/astral-sh/uv:0.6-python3.11-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Install third-party dependencies first for optimal Docker layer caching
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy application source and install the local package
COPY src ./src
RUN uv sync --frozen --no-dev


FROM python:3.11-slim-bookworm AS runtime

# Install runtime native dependencies for Discord voice (Opus) and YouTube audio streaming (FFmpeg)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libopus0 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Deno JS runtime required by yt-dlp for YouTube EJS extraction
COPY --from=denoland/deno:bin-2.9.9 /deno /usr/local/bin/deno

# Run as a non-root user with write access to /app
RUN groupadd -r app && useradd -r -g app -d /app app

WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/src /app/src

RUN chown app:app /app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LOG_FILE=""

USER app

CMD ["python", "-m", "bot.main"]
