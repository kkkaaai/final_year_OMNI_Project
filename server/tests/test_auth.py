from fastapi.testclient import TestClient


def test_signup_returns_token(client: TestClient) -> None:
    r = client.post("/auth/signup", json={"email": "a@b.com", "password": "hunter2hunter2", "name": "Kai"})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "a@b.com"
    assert body["token"]


def test_signup_rejects_duplicate(client: TestClient) -> None:
    payload = {"email": "dup@b.com", "password": "hunter2hunter2"}
    assert client.post("/auth/signup", json=payload).status_code == 201
    assert client.post("/auth/signup", json=payload).status_code == 409


def test_login_roundtrip(client: TestClient) -> None:
    client.post("/auth/signup", json={"email": "c@b.com", "password": "hunter2hunter2"})

    r = client.post("/auth/login", json={"email": "c@b.com", "password": "hunter2hunter2"})
    assert r.status_code == 200
    assert r.json()["token"]


def test_login_wrong_password(client: TestClient) -> None:
    client.post("/auth/signup", json={"email": "d@b.com", "password": "hunter2hunter2"})
    r = client.post("/auth/login", json={"email": "d@b.com", "password": "wrongwrongwrong"})
    assert r.status_code == 401


def test_messages_require_auth(client: TestClient) -> None:
    assert client.get("/messages").status_code == 401
