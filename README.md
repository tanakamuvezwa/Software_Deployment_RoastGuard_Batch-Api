# RoastGuard Batch API

Small FastAPI service for peanut butter roast batch QC, built for the ESOF401 Software Deployment & Maintenance assignment. The batch log is in memory and resets when the API container restarts. Structured request logs are emitted as one-line JSON to stdout.

**Author:** Kuorwell Malook Baballah  
**Stack:** Python, FastAPI, Docker, Docker Compose, Prometheus, Grafana, Loki, OpenTelemetry, GitHub Actions, and pytest.

## Run the full stack

From the repository root, copy and paste:

```sh
cp .env.example .env
docker compose up --build -d
```

Open API docs at http://localhost:8000/docs, Prometheus at http://localhost:9090, and Grafana at http://localhost:3000 (login: `admin`; password: `changeme` unless `GRAFANA_PASSWORD` is set in `.env`).

## Generate sample traffic

```sh
curl http://localhost:8000/health
curl -X POST http://localhost:8000/batches -H 'Content-Type: application/json' -d '{"batch_id":"RG-1","raw_weight_kg":10,"output_weight_kg":8.4,"roast_temp_c":150,"moisture_pct":4.5}'
curl http://localhost:8000/batches
curl 'http://localhost:8000/qc-check?batch_id=RG-1&simulate_delay_ms=250'
curl 'http://localhost:8000/qc-check?batch_id=RG-1&force_error=true'
```

## Tear down

```sh
docker compose down
```

## Local development

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
uvicorn main:app --reload
```

`OWNER_TAG` is read from the environment; set it in `.env` to customize health output and JSON logs. `/metrics` exports `http_requests_total` labeled by method, path, and status plus the `http_request_duration_seconds` histogram. `/batches` accepts batch_id, raw_weight_kg, output_weight_kg, roast_temp_c, and moisture_pct; in-spec batches return HTTP 201 with yield percent. Out-of-spec roast temperature (outside 130–175 °C) or moisture (8% or higher) returns HTTP 422 and a WARNING log.
