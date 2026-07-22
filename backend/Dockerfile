FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    libpq-dev \
    curl \
    fonts-noto \
    fonts-dejavu \
    libcairo2 \
    libcairo2-dev \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libglib2.0-0 \
    shared-mime-info \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --upgrade pip

# Install CPU-only torch first so pip never resolves the CUDA build
# (sentence-transformers pulls in torch, which defaults to the ~2GB+ GPU variant)
RUN pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu

# Then install the rest, with retry/timeout tolerance for flaky networks
RUN pip install --default-timeout=120 --retries 10 -r requirements.txt

# Download the spaCy NER model used by entity_detection.py
RUN python -m spacy download en_core_web_sm

COPY . .

RUN mkdir -p /app/storage

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]