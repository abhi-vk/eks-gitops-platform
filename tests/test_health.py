from app import create_app


def test_health_is_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_ready_when_database_is_reachable(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ready"}


def test_not_ready_when_database_is_unreachable():
    broken = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite:////no/such/dir/x.db"})
    response = broken.test_client().get("/ready")
    assert response.status_code == 503
    # Liveness must stay OK: restarting the pod would not fix the database.
    assert broken.test_client().get("/health").status_code == 200


def test_metrics_endpoint(client):
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert b"http_requests_total" in response.data


def test_index_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Incident Tracker" in response.data
