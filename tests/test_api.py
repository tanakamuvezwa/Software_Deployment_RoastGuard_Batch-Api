from fastapi.testclient import TestClient

from main import app, batches

client = TestClient(app)


def setup_function():
    batches.clear()


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "roastguard-api"


def test_create_valid_batch():
    response = client.post("/batches", json={"batch_id": "RG-1", "raw_weight_kg": 10,
        "output_weight_kg": 8.5, "roast_temp_c": 150, "moisture_pct": 4.2})
    assert response.status_code == 201
    assert response.json()["yield_pct"] == 85


def test_create_out_of_spec_batch():
    response = client.post("/batches", json={"batch_id": "RG-2", "raw_weight_kg": 10,
        "output_weight_kg": 8, "roast_temp_c": 180, "moisture_pct": 4})
    assert response.status_code == 422


def test_qc_error():
    response = client.get("/qc-check?batch_id=RG-1&force_error=true")
    assert response.status_code == 500
    assert response.json()["detail"] == "simulated QC failure"
