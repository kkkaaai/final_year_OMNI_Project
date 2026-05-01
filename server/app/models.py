from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MessageRole(StrEnum):
    user = "user"
    assistant = "assistant"
    system = "system"


class DeviceKind(StrEnum):
    phone = "phone"
    pebble = "pebble"
    dashboard = "dashboard"


class IntegrationAuthType(StrEnum):
    none = "none"
    api_key = "api_key"
    oauth = "oauth"


class IntegrationTransport(StrEnum):
    streamable_http = "streamable_http"
    sse = "sse"


class IntegrationStatus(StrEnum):
    active = "active"
    error = "error"
    disabled = "disabled"


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    devices: Mapped[list["Device"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    messages: Mapped[list["Message"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    api_tokens: Mapped[list["ApiToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    integrations: Mapped[list["Integration"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[DeviceKind] = mapped_column(SAEnum(DeviceKind, name="device_kind"), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    push_token: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="devices")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[MessageRole] = mapped_column(SAEnum(MessageRole, name="message_role"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="messages")


class ApiToken(Base):
    """
    Long-lived developer token for hitting /api/inbound/message (and future
    /api endpoints). Only the sha256 of the plaintext is stored — the user
    sees the full token once at creation, never again. `prefix` is the first
    few characters shown in lists so a token is identifiable without leaking.
    """

    __tablename__ = "api_tokens"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="api_tokens")


class Integration(Base):
    """
    A connected MCP server. `auth_ciphertext` holds the Fernet-encrypted
    secret when `auth_type == api_key`. `tools_cache` is the last-seen list
    of tool descriptors (prefixed name + raw name + input schema) so the
    agent turn doesn't re-fetch on every request.
    """

    __tablename__ = "integrations"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    server_url: Mapped[str] = mapped_column(String(500), nullable=False)
    transport: Mapped[IntegrationTransport] = mapped_column(
        SAEnum(IntegrationTransport, name="integration_transport"),
        nullable=False,
        default=IntegrationTransport.streamable_http,
    )
    auth_type: Mapped[IntegrationAuthType] = mapped_column(SAEnum(IntegrationAuthType, name="integration_auth_type"), nullable=False)
    auth_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    # OAuth-specific (auth_type == oauth)
    access_token_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lifecycle
    status: Mapped[IntegrationStatus] = mapped_column(SAEnum(IntegrationStatus, name="integration_status"), nullable=False, default=IntegrationStatus.active)
    status_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    tools_cache: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    last_tools_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="integrations")


class OAuthClient(Base):
    """
    Cached Dynamic Client Registration (DCR) result per upstream MCP server.
    DCR is idempotent in spirit but slow + the spec lets servers re-issue a
    fresh client_id; we cache so we don't re-register on every connect.
    """

    __tablename__ = "oauth_clients"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    server_url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    client_id: Mapped[str] = mapped_column(String(500), nullable=False)
    client_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The discovered metadata + the raw DCR response — handy for debugging
    # and means we don't re-discover on every flow.
    authorization_endpoint: Mapped[str] = mapped_column(String(500), nullable=False)
    token_endpoint: Mapped[str] = mapped_column(String(500), nullable=False)
    registration_response: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class OAuthState(Base):
    """
    Short-lived row for the redirect dance. Stores the PKCE verifier + the
    integration we're connecting, keyed by the random `state` we hand to the
    auth server. Pruned after successful callback or expiry.
    """

    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    integration_id: Mapped[UUID] = mapped_column(Uuid(), ForeignKey("integrations.id", ondelete="CASCADE"), nullable=False)
    code_verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
