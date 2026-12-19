# OpenShift-friendly FastAPI image (non-root, arbitrary UID compatible).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/app \
    API_HOST=0.0.0.0 \
    API_PORT=8080

WORKDIR /app

# Install dependencies as root, then drop privileges via OpenShift's arbitrary UID.
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt \
    && mkdir -p /app \
    && chgrp -R 0 /app \
    && chmod -R g=u /app

COPY app ./app

# Do not set a fixed USER — OpenShift assigns an arbitrary non-root UID.
# Ensure the process can write under /app if needed.
EXPOSE 8080

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
