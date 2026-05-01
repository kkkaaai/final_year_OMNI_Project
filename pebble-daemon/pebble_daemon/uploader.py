import logging

import httpx

logger = logging.getLogger(__name__)


class UploadError(RuntimeError):
    pass


class BrainClient:
    """Minimal httpx wrapper for omni-brain's voice endpoints."""

    def __init__(self, server_url: str, token: str, timeout: float = 30.0):
        self._base = server_url.rstrip("/")
        self._token = token
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def login(self, email: str, password: str) -> str:
        """Exchange email+password for a JWT. Raises UploadError on failure."""
        try:
            response = httpx.post(
                f"{self._base}/auth/login",
                json={"email": email, "password": password},
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise UploadError(f"network error: {exc}") from exc
        if response.status_code >= 400:
            raise UploadError(f"login {response.status_code}: {response.text[:200]}")
        return response.json()["token"]

    def voice_begin(self) -> None:
        try:
            response = httpx.post(
                f"{self._base}/voice/begin",
                headers=self._headers(),
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise UploadError(f"voice/begin network error: {exc}") from exc
        if response.status_code >= 400:
            raise UploadError(f"voice/begin {response.status_code}: {response.text[:200]}")

    def upload_voice(self, wav_bytes: bytes, filename: str = "clip.wav") -> dict:
        try:
            response = httpx.post(
                f"{self._base}/voice",
                headers=self._headers(),
                files={"file": (filename, wav_bytes, "audio/wav")},
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise UploadError(f"voice network error: {exc}") from exc
        if response.status_code >= 400:
            raise UploadError(f"voice {response.status_code}: {response.text[:200]}")
        return response.json()
