# KiyaContact: one container serves the React app and the Python API.

# 1) Build the web app
FROM node:20-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2) Run the planner (standard library only)
FROM python:3.12-slim
# a headless browser (with Urdu fonts) writes the PDF invoices
RUN apt-get update && apt-get install -y --no-install-recommends chromium fonts-noto-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000
COPY *.py ./
COPY data/ data/
COPY samples/ samples/
COPY --from=web /web/dist web/dist
EXPOSE 8000
CMD ["python", "server.py"]
