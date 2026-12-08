# CausalTrace backend (CPU only). NOTE: written but not built/tested locally (Docker not installed on the dev machine).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 KMP_DUPLICATE_LIB_OK=TRUE TOKENIZERS_PARALLELISM=false
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY causaltrace ./causaltrace
COPY scripts ./scripts
COPY tests ./tests
COPY pytest.ini .
# Pre-download the embedding model so the container starts offline-capable.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
EXPOSE 8000
CMD ["uvicorn", "causaltrace.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
