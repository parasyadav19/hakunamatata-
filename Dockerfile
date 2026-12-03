# syntax=docker/dockerfile:1
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEEPFACE_HOME=/app/.deepface \
    TF_CPP_MIN_LOG_LEVEL=2

# OpenCV headless and TensorFlow need these system libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies first so this layer is cached when only code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Runtime folders. Mount volumes here so data survives rebuilds.
RUN mkdir -p face_db temp .deepface

EXPOSE 8000

# Single worker: face embeddings live in memory per process
RUN mkdir -p data/face_db data/temp data/daily_reports
CMD ["fastapi", "run", "app/main.py", "--host", "0.0.0.0", "--port", "8000"]