from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_home_serves_the_app_page(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>LeetCoach</title>" in response.text


def test_favicon_is_not_an_error(client: TestClient) -> None:
    assert client.get("/favicon.ico").status_code == 204
