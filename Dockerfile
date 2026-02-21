# Perfeto API backend (FastAPI)
FROM python:3.11-slim

WORKDIR /app

# System deps (optional, for health)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Project and backend deps (perfeto + backend)
COPY pyproject.toml ./
COPY perfeto ./perfeto
COPY backend ./backend

RUN pip install --no-cache-dir -e ".[backend]"

# Persist DB and user data
ENV PERFETO_DIR=/app/.perfeto
VOLUME /app/.perfeto

EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

