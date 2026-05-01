import logging
import threading

from pebble_sdk import AudioClip, Hello, PebbleClient
from pebble_sdk.transcribe import pcm_to_wav_bytes

from pebble_daemon.config import DaemonConfig
from pebble_daemon.uploader import BrainClient, UploadError

logger = logging.getLogger(__name__)


def run(config: DaemonConfig, pebble: PebbleClient | None = None) -> None:
    """Wire a PebbleClient to omni-brain and block until interrupted."""
    client = pebble or PebbleClient.auto()
    brain = BrainClient(config.server_url, config.token)

    def on_hello(evt: Hello) -> None:
        logger.info("pebble ready: device=%s fw=%s", evt.device, evt.fw)

    def on_button_down() -> None:
        logger.info("listening…")
        # Don't block the event loop on network; offload to a worker thread.
        threading.Thread(target=_safe_begin, args=(brain,), daemon=True).start()

    def on_audio_clip(clip: AudioClip) -> None:
        logger.info("got clip: %.2fs @ %d Hz", clip.duration_s, clip.sr)
        threading.Thread(target=_safe_upload, args=(brain, clip), daemon=True).start()

    client.on_hello(on_hello)
    client.on_button_down(on_button_down)
    client.on_audio_clip(on_audio_clip)

    logger.info("daemon running, Ctrl-C to stop — server=%s user=%s",
                config.server_url, config.email)
    client.run()


def _safe_begin(brain: BrainClient) -> None:
    try:
        brain.voice_begin()
    except UploadError as exc:
        logger.warning("voice/begin failed: %s", exc)


def _safe_upload(brain: BrainClient, clip: AudioClip) -> None:
    wav = pcm_to_wav_bytes(clip.pcm, sr=clip.sr, bits=clip.bits, ch=clip.ch)
    try:
        result = brain.upload_voice(wav)
    except UploadError as exc:
        logger.warning("voice upload failed: %s", exc)
        return
    logger.info("transcript: %s", result.get("transcript", "(none)"))
