# -----------------------------------------------------------------------
# Bug Triage OpenEnv — Dockerfile
#
# HF Spaces requirements:
#   - Runs as non-root user (uid 1000)
#   - Listens on port 7860
#   - Must respond to GET /health within 30s of start
#
# Local dev:
#   docker build -t bug-triage-env .
#   docker run -p 7860:7860 bug-triage-env
#   curl http://localhost:7860/health
# -----------------------------------------------------------------------

FROM python:3.11-slim

# Create non-root user required by HF Spaces
RUN useradd -m -u 1000 -s /bin/bash appuser

WORKDIR /app

# Install system deps (gcc needed for some pip wheels)
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies before copying app code
# (maximises Docker layer cache on code-only changes)
COPY server/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /tmp/requirements.txt

# Copy application code
COPY . /app/

# Set correct ownership
RUN chown -R appuser:appuser /app

USER appuser

# HF Spaces uses port 7860
EXPOSE 7860

# Health check — openenv validate pings /health
HEALTHCHECK \
    --interval=20s \
    --timeout=10s \
    --start-period=30s \
    --retries=3 \
    CMD curl -f http://localhost:7860/health || exit 1

# Start server — single worker is fine for HF Spaces free tier
CMD ["uvicorn", "server.app:app", \
     "--host", "0.0.0.0", \
     "--port", "7860", \
     "--workers", "1", \
     "--log-level", "info"]
