import logging

import click

from pebble_daemon import config as cfg
from pebble_daemon.runner import run as run_daemon
from pebble_daemon.uploader import BrainClient, UploadError


@click.group()
def cli() -> None:
    """OMNI pebble → omni-brain USB bridge."""


@cli.command()
@click.option("--server-url", default=cfg.DEFAULT_SERVER_URL, show_default=True,
              help="omni-brain base URL")
@click.option("--email", prompt=True)
@click.password_option(confirmation_prompt=False)
def login(server_url: str, email: str, password: str) -> None:
    """Sign in once and cache the JWT under ~/.omni/pebble-daemon.toml."""
    client = BrainClient(server_url, token="")
    try:
        token = client.login(email, password)
    except UploadError as exc:
        raise click.ClickException(str(exc)) from exc
    path = cfg.save(cfg.DaemonConfig(server_url=server_url, token=token, email=email))
    click.echo(f"saved credentials to {path}")


@cli.command("run")
@click.option("--log-level", default="INFO", show_default=True)
def run(log_level: str) -> None:
    """Connect to the pebble and start uploading audio clips."""
    logging.basicConfig(level=log_level, format="%(asctime)s %(levelname)s %(message)s")
    try:
        config = cfg.load()
    except cfg.ConfigError as exc:
        raise click.ClickException(str(exc)) from exc
    run_daemon(config)


if __name__ == "__main__":
    cli()
