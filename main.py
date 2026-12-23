"""RoastGuard batch QC API."""
import json
import logging
import os
import time
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response
from opentelemetry import trace

SERVICE = "roastguard-api"
OWNER_TAG = os.getenv("OWNER_TAG", "student")
logging.basicConfig(level=logging.INFO, stream=__import__("sys").stdout)
logger = logging.getLogger("roastguard")
REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
DURATION = Histogram("http_request_duration_seconds", "HTTP request duration")
app = FastAPI(title="RoastGuard Batch API", openapi_tags=[{"name": "Default"}])
batches: list[dict] = []
if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", SERVICE)}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)


def log_event(level: str, method: str, path: str, status: int, latency: float, msg: str) -> None:
    record = {"ts": datetime.now(timezone.utc).isoformat(), "level": level,
              "service": SERVICE, "owner": OWNER_TAG, "method": method, "path": path,
              "status": status, "latency_ms": round(latency, 2), "msg": msg}
    logger.log(getattr(logging, level), json.dumps(record, separators=(",", ":")))


@app.middleware("http")
async def observe_requests(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    level = "INFO"
    msg = "request completed"
    with tracer.start_as_current_span(f"{request.method} {request.url.path}") as span:
        span.set_attribute("http.request.method", request.method)
        span.set_attribute("url.path", request.url.path)
        try:
            response = await call_next(request)
            status = response.status_code
            if status >= 500:
                level, msg = "ERROR", "request failed"
            elif status >= 400:
                level, msg = "WARNING", "request rejected"
            return response
        except Exception as error:
            level, msg = "ERROR", "unhandled request error"
            span.record_exception(error)
            span.set_status(trace.Status(trace.StatusCode.ERROR))
            raise
        finally:
            span.set_attribute("http.response.status_code", status)
            if status >= 500:
                span.set_status(trace.Status(trace.StatusCode.ERROR))
            elapsed = time.perf_counter() - start
            REQUESTS.labels(request.method, request.url.path, str(status)).inc()
            DURATION.observe(elapsed)
            log_event(level, request.method, request.url.path, status, elapsed * 1000, msg)


class Batch(BaseModel):
    batch_id: str = Field(min_length=1)
    raw_weight_kg: float = Field(gt=0)
    output_weight_kg: float = Field(gt=0)
    roast_temp_c: float
    moisture_pct: float = Field(ge=0)


@app.get("/health", tags=["Default"])
def health():
    return {"status": "ok", "service": SERVICE, "owner": OWNER_TAG}


@app.get("/metrics", tags=["Default"])
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/batches", tags=["Default"])
def list_batches():
    return batches


@app.post("/batches", status_code=201, tags=["Default"])
def create_batch(batch: Batch):
    if not 130 <= batch.roast_temp_c <= 175 or batch.moisture_pct >= 8.0:
        log_event("WARNING", "POST", "/batches", 422, 0, "batch outside QC specification")
        raise HTTPException(status_code=422, detail="batch outside QC specification")
    result = batch.model_dump()
    result["yield_pct"] = round(100 * batch.output_weight_kg / batch.raw_weight_kg, 2)
    batches.append(result)
    return result


@app.get("/qc-check", tags=["Default"])
def qc_check(batch_id: str = "RG-1", simulate_delay_ms: int = Query(default=0, ge=0, le=10000), force_error: bool = False):
    time.sleep(simulate_delay_ms / 1000)
    if force_error:
        log_event("ERROR", "GET", "/qc-check", 500, simulate_delay_ms, f"QC failed for {batch_id}")
        raise HTTPException(status_code=500, detail="simulated QC failure")
    return {"batch_id": batch_id, "qc_status": "passed"}
