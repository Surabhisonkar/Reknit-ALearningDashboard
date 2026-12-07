# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first: this layer is rebuilt only when requirements.txt changes.
# (psycopg-binary and friends ship wheels, so no compiler or system packages are needed.)
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY entrypoint.sh ./

# Fixed numeric UID so orchestrators can enforce "runAsNonRoot". Nothing in the image is
# writable by this user, and the service writes nothing to disk.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER 10001

EXPOSE 8000

# Liveness only (/health never touches the database), so a database blip cannot make the
# orchestrator restart a perfectly healthy process. Use /ready for traffic readiness.
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

# Invoked through `sh` so it works even if a Windows checkout lost the executable bit.
ENTRYPOINT ["sh", "/app/entrypoint.sh"]
