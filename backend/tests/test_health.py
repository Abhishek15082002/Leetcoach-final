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


def test_website_files_are_served_with_the_right_types(client: TestClient) -> None:
    """Browsers refuse scripts sent as plain text, and old cached files hide a new design."""
    for path, kind in [("js/app.js", "text/javascript"), ("css/style.css", "text/css"),
                       ("fonts/barlow-400.woff2", "font/woff2")]:
        response = client.get(f"/static/{path}")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(kind)
        assert response.headers["cache-control"] == "no-cache"
    assert client.get("/").headers["cache-control"] == "no-cache"
