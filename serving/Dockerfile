# Build from the repo root: docker build -f serving/Dockerfile .
FROM python:3.12-slim
LABEL org.opencontainers.image.source=https://github.com/Vedant-47/ml-platform
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY serving/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y pip setuptools wheel
COPY serving/service.py models/triage/features.py ./
RUN useradd --uid 10001 --create-home app
USER 10001
ENV BENTOML_DO_NOT_TRACK=True BENTOML_HOME=/tmp/bentoml PYTHONUNBUFFERED=1
EXPOSE 3000
CMD ["bentoml", "serve", "service:Triage", "--host", "0.0.0.0", "--port", "3000"]
