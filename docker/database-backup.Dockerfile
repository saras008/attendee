FROM postgres:16-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-asyncpg python3-cryptography python3-sqlalchemy && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY app/__init__.py app/__init__.py
COPY app/backups/ app/backups/
COPY app/security/database_roles.py app/security/database_roles.py
ENV PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /app/database-archives && chown 10001:10001 /app/database-archives
USER 10001:10001
ENTRYPOINT ["python3", "-m", "app.backups.database_worker"]
