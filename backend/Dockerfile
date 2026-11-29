# Recipe for a Linux image of our backend. Used by the RQ worker (RQ needs Linux).
FROM python:3.11-slim

# Don't write .pyc files; print logs immediately; find our code in /app.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app

WORKDIR /app

# Install only the LIBRARIES listed in pyproject.toml (not our own package), first:
# Docker caches this layer, so code edits rebuild in seconds.
COPY pyproject.toml ./
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > /tmp/requirements.txt \
    && pip install --no-cache-dir -r /tmp/requirements.txt

# Then copy the real code.
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

# Default command: a worker listening on the "sync" queue.
CMD ["rq", "worker", "sync", "--url", "redis://redis:6379/0"]
