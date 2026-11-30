import io
import pytest
from fastapi.testclient import TestClient

def login_user(client):
    client.post("/api/auth/register", json={"name": "Test", "email": "test@example.com", "password": "password123"})

def test_upload_csv(client):
    login_user(client)
    csv_content = "Date,Region,Revenue\n2025-01-01,South,$100\n2025-01-02,North,$200\n"
    res = client.post(
        "/api/datasets",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["row_count"] == 2
    assert data["name"] == "test.csv"

    ds_id = data["id"]
    health = client.get(f"/api/datasets/{ds_id}/health")
    assert health.status_code == 200
    h = health.json()
    assert h["row_count"] == 2
    assert len(h["columns"]) == 3

def test_other_user_cannot_read(client):
    login_user(client)
    csv_content = "A\n1\n"
    res = client.post("/api/datasets", files={"file": ("t.csv", io.BytesIO(csv_content.encode()), "text/csv")})
    ds_id = res.json()["id"]

    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "UserB", "email": "b@e.com", "password": "password123"})
    
    assert client.get(f"/api/datasets/{ds_id}/health").status_code == 404
    assert client.delete(f"/api/datasets/{ds_id}").status_code == 404

def test_delete_dataset(client):
    login_user(client)
    res = client.post("/api/datasets", files={"file": ("t.csv", io.BytesIO(b"A\n1\n"), "text/csv")})
    ds_id = res.json()["id"]
    assert client.delete(f"/api/datasets/{ds_id}").status_code == 200
    assert client.get("/api/datasets").json() == []