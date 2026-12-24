FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
# Compiled while building: on the free plan's tenth of a CPU, compiling at every start would take about a minute
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /srv
RUN pip install --no-cache-dir uv
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/app ./app
RUN python -m compileall -q app
COPY backend/start.sh ./start.sh
COPY backend/evals/report.json ./evals/report.json
COPY --from=web /web/dist ./static
RUN useradd --system --user-group app && chown app:app /srv
EXPOSE 8000
# Starts as root only to take over the mounted disk, then runs as "app"
CMD ["sh", "/srv/start.sh"]
