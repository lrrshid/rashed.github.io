# Offline build of the Capability Portfolio Command image, for an air-gapped server (cpc-kit; README.txt).
# Same as predeployment/Dockerfile, except the Python packages come from ./wheels (no internet needed) and the base
# image python:3.12.10-slim-bookworm is loaded first from python-3.12.10-slim-bookworm.tar (install.sh does it).

FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_LISTEN=0.0.0.0:8080 \
    APP_THREADS=8 \
    FLASK_APP=wsgi

WORKDIR /app

# Packages first (a code change does not reinstall them): runtime only, pinned by constraints.txt.
COPY wheels/ /tmp/wheels/
COPY requirements-linux.txt constraints.txt /tmp/
RUN pip install --no-index --find-links /tmp/wheels -r /tmp/requirements-linux.txt -c /tmp/constraints.txt \
    && rm -rf /tmp/wheels /tmp/requirements-linux.txt /tmp/constraints.txt

COPY backend/ backend/
COPY frontend/ frontend/
COPY db/ db/

# Byte-code compiled now (the container's filesystem is read-only). A user without a login and without write access
# to the code; only /app/data is writable (the volume cpc-data): the built-in database, uploaded documents, scheduled
# reports and the demo's settings key.
RUN python -m compileall -q /app/backend \
    && useradd --system --uid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin app \
    && mkdir -p /app/data && chown app:app /app/data
USER app

WORKDIR /app/backend
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=6s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=5).status == 200 else 1)"]

# waitress, one process (backend/serve.py: the sign-in throttle counts in memory), APP_THREADS threads.
CMD ["python", "serve.py"]
