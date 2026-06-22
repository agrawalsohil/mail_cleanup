# Multi-stage build: compile the React SPA, then serve it from the FastAPI backend
# in one self-contained container. Runs anywhere Docker does (localhost, home server,
# or any container host).

# --- Stage 1: build the frontend ---
FROM node:20-alpine AS frontend
WORKDIR /fe
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# --- Stage 2: backend + bundled SPA ---
FROM python:3.12-slim AS app
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    DATA_DIR=/data

COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir . && mkdir -p /data

# Bundle the compiled SPA so FastAPI serves it at "/".
COPY --from=frontend /fe/dist ./app/static

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
