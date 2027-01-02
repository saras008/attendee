FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl ca-certificates \
    libjpeg-dev zlib1g-dev libwebp-dev libfreetype-dev libtiff-dev libopenjp2-7-dev liblcms2-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app
COPY tests ./tests
COPY scripts/seed_position_demo_data.py ./scripts/seed_position_demo_data.py
COPY scripts/provision_security.py ./scripts/provision_security.py

RUN mkdir -p /app/database-archives /app/models /app/alerts /app/storage/state /app/storage/attendance-evidence && \
    useradd --create-home --uid 10001 appuser && \
    chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
