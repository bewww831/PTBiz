def test_root_endpoint(authenticated_client):
    response = authenticated_client.get("/")

    assert response.status_code == 200
    assert response.json()["message"] == "Welcome to PTBiz API"


def test_health_endpoint(authenticated_client):
    response = authenticated_client.get("/api/v1/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert data["application"] == "PTBiz API"


def test_invalid_endpoint(authenticated_client):
    response = authenticated_client.get("/invalid-endpoint")

    assert response.status_code == 404


def test_cors_configuration(authenticated_client):
    response = authenticated_client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_disallowed_cors_origin(authenticated_client):
    response = authenticated_client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
