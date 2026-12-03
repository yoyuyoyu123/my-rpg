# Stage 1: Build Wuji RPG 2.0 React/Vite Frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /build/v2/frontend
COPY v2/frontend/package.json v2/frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY v2/frontend/ ./
RUN npm run build

# Stage 2: Lightweight Python Runtime (e2-micro 1 GB RAM friendly)
FROM python:3.12-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/v2/backend \
    WUJI_V2_DATA_DIR=/app/v2/backend/data \
    WUJI_V2_STATIC_DIR=/app/v2/frontend/dist

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Required shared data & research corpus
COPY data/worlds/catalog.json ./data/worlds/catalog.json
COPY research/research_db.json research/tag_ontology.json ./research/
COPY backend/app/domain/world_content.py backend/app/domain/rules.py ./backend/app/domain/

# Wuji 2.0 backend & built frontend static assets
COPY v2/backend/app ./v2/backend/app
COPY --from=frontend-builder /build/v2/frontend/dist ./v2/frontend/dist

RUN mkdir -p /app/v2/backend/data

EXPOSE 18800

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:18800/api/v2/health', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "18800", "--workers", "1"]
