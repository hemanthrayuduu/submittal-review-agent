FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web .
RUN npm run build

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
COPY --from=ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH=/app/.venv/bin:$PATH \
    FASTEMBED_CACHE_PATH=/opt/models SUBMITTAL_DATA_DIR=/data
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
RUN useradd --uid 10001 --create-home app && mkdir /data /opt/models && chown app /data /opt/models
# The search model is part of the image, so the app never has to download anything while it runs.
USER app
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"
USER root
COPY submittal_review submittal_review
COPY results results
RUN uv sync --locked --no-dev --no-editable
COPY --from=web /web/dist web/dist
USER app
VOLUME /data
EXPOSE 8000
CMD ["submittal", "serve", "--host", "0.0.0.0"]
