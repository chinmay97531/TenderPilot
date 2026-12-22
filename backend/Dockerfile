# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.12 AS uv
FROM python:3.12-slim-bookworm AS build
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project

FROM python:3.12-slim-bookworm AS runtime
RUN groupadd --gid 10001 tenderpilot && useradd --uid 10001 --gid 10001 --no-create-home tenderpilot
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN install -d -o 10001 -g 10001 -m 0700 /local-data
COPY --from=build /app/.venv /app/.venv
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]

# Optional, offline scan review. Never install OCR into the default service image.
FROM runtime AS scan-review
USER root
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && apt-get clean
USER 10001:10001
ENTRYPOINT ["python", "-m", "app.modules.review_scan"]

FROM runtime AS service
