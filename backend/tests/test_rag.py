import io

def test_schema_search_and_glossary(client):
    client.post("/api/auth/register", json={"name": "Test", "email": "test@example.com", "password": "password123"})
    
    csv = "Date,Region,Revenue\n2025-01-01,South,100\n"
    res = client.post("/api/datasets", files={"file": ("t.csv", io.BytesIO(csv.encode()), "text/csv")})
    ds_id = res.json()["id"]

    # Test Search
    search_res = client.get(f"/api/datasets/{ds_id}/schema-search?q=income")
    assert search_res.status_code == 200

    # Test Glossary
    glossary_payload = {
        "dataset_id": ds_id,
        "term": "income",
        "definition": "Total revenue generated from sales."
    }
    term_res = client.post("/api/glossary", json=glossary_payload)
    assert term_res.status_code == 200
    term_id = term_res.json()["id"]

    # Search again to see if glossary term appears
    search_res2 = client.get(f"/api/datasets/{ds_id}/schema-search?q=income")
    assert "Glossary: income" in search_res2.json()["results"][0]

    # Delete glossary
    del_res = client.delete(f"/api/glossary/{term_id}")
    assert del_res.status_code == 200