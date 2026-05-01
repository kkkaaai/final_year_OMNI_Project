import os
import tomllib
from dataclasses import dataclass, asdict
from pathlib import Path

CONFIG_DIR = Path(os.path.expanduser("~")) / ".omni"
CONFIG_PATH = CONFIG_DIR / "pebble-daemon.toml"
DEFAULT_SERVER_URL = "https://omni-brain.fly.dev"


class ConfigError(RuntimeError):
    pass


@dataclass
class DaemonConfig:
    server_url: str
    token: str
    email: str

    def to_toml(self) -> str:
        # Hand-written (tomllib is read-only in stdlib). Minimal quoting —
        # tokens/emails don't contain characters that need escaping.
        return (
            f'server_url = "{self.server_url}"\n'
            f'email = "{self.email}"\n'
            f'token = "{self.token}"\n'
        )


def load() -> DaemonConfig:
    if not CONFIG_PATH.exists():
        raise ConfigError(f"no config at {CONFIG_PATH}. run `pebble-daemon login` first.")
    with CONFIG_PATH.open("rb") as f:
        data = tomllib.load(f)
    missing = [k for k in ("server_url", "token", "email") if k not in data]
    if missing:
        raise ConfigError(f"config missing keys: {missing}")
    return DaemonConfig(**{k: data[k] for k in ("server_url", "token", "email")})


def save(config: DaemonConfig) -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(config.to_toml())
    os.chmod(CONFIG_PATH, 0o600)
    return CONFIG_PATH
