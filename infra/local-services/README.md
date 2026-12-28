# Local services: storage and MLflow

1. Copy `.env.example` to `.env` and set your own keys.
2. `docker compose up -d --build`
3. `docker compose exec -T mlflow python - < smoke_test.py`

MLflow: http://localhost:5000. Both ports listen on this machine only.
`docker compose stop` frees the memory and keeps the data.
