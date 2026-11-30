from app.services.sql_guard import validate_sql

def test_valid_select():
    valid, sql = validate_sql("SELECT * FROM data")
    assert valid is True
    assert "LIMIT 5000" in sql

def test_forbidden_table():
    valid, msg = validate_sql("SELECT * FROM users")
    assert valid is False
    assert "not allowed" in msg

def test_forbidden_function():
    valid, msg = validate_sql("SELECT read_csv('secret.csv') FROM data")
    assert valid is False
    assert "blocked" in msg

def test_multiple_statements():
    valid, msg = validate_sql("SELECT * FROM data; DROP TABLE data;")
    assert valid is False
    assert "Exactly one statement" in msg

def test_not_select():
    valid, msg = validate_sql("DELETE FROM data")
    assert valid is False
    assert "Only SELECT statements" in msg