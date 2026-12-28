# Training, monitoring and replay jobs. Build from the repo root.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
WORKDIR /app
COPY models/triage/pyproject.toml models/triage/uv.lock ./
RUN uv sync --frozen --no-dev --no-cache --link-mode copy

FROM python:3.12-slim-bookworm
LABEL org.opencontainers.image.source=https://github.com/Vedant-47/ml-platform
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libgomp1 git openssh-client \
    && rm -rf /var/lib/apt/lists/* && pip uninstall -y pip setuptools wheel
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY models/triage/*.py pipelines/release.sh ./
RUN useradd --uid 10001 --create-home app
USER 10001
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 MLFLOW_DISABLE_AGENT_HINT=1 HOME=/tmp
ENTRYPOINT ["python"]
