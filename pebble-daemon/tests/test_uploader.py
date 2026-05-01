import httpx
import pytest

from pebble_daemon.uploader import BrainClient, UploadError


def _mock_client(handler):
    """Monkeypatch httpx so BrainClient's httpx.post calls route through our handler."""
    transport = httpx.MockTransport(handler)
    return transport


@pytest.fixture
def patched_httpx(monkeypatch: pytest.MonkeyPatch):
    """Redirect every httpx.post call the uploader makes to a mock transport."""

    def install(handler):
        def fake_post(url, **kwargs):
            with httpx.Client(transport=httpx.MockTransport(handler)) as c:
                return c.post(url, **kwargs)

        monkeypatch.setattr("pebble_daemon.uploader.httpx.post", fake_post)

    return install


def test_login_returns_token(patched_httpx) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/auth/login"
        return httpx.Response(200, json={"token": "tok-123", "user": {"id": "u1", "email": "k@x.com", "name": None}})

    patched_httpx(handler)
    token = BrainClient("http://localhost:8000", token="").login("k@x.com", "pw")
    assert token == "tok-123"


def test_login_raises_on_401(patched_httpx) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "bad password"})

    patched_httpx(handler)
    with pytest.raises(UploadError):
        BrainClient("http://localhost:8000", token="").login("k@x.com", "pw")


def test_upload_voice_sends_multipart(patched_httpx) -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = request.content
        return httpx.Response(200, json={"transcript": "hi", "user_message_id": "u", "assistant_message_id": "a"})

    patched_httpx(handler)
    result = BrainClient("http://localhost:8000", token="jwt").upload_voice(b"wav-bytes")

    assert captured["path"] == "/voice"
    assert captured["auth"] == "Bearer jwt"
    assert b"wav-bytes" in captured["body"]
    assert result["transcript"] == "hi"


def test_voice_begin_hits_endpoint(patched_httpx) -> None:
    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(request.url.path)
        return httpx.Response(204)

    patched_httpx(handler)
    BrainClient("http://localhost:8000", token="jwt").voice_begin()
    assert hits == ["/voice/begin"]
