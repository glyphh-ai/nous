"""nous_voice: text to speech, an output of Nous and not an intelligence of its own.

    speak  {text, voice?}  the text read aloud by Kokoro (82M parameters, ONNX, int8, on the CPU), the audio a 16-bit
           mono WAV at 24 kHz, base64: {audio, mime, seconds, ms, voice, engine, text}. The text always comes back
           with it: every spoken reply has its words.
    voices {}              the voices it can speak in.

Nous's own voice is a blend of two of Kokoro's (bm_fable and am_onyx), its style vectors mixed, a little slower than
either: a voice none of the stock ones is. The model files are fetched once into the data folder from the
kokoro-onnx release and checked by SHA-256 before use (docs/voice.md: Kokoro and Piper compared)."""

from __future__ import annotations

import base64
import hashlib
import io
import re
import time
import wave
from pathlib import Path
from typing import Any

from rrotor import Ctx, Result

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
FILES = {
    "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
NOUS = {"bm_fable": 0.55, "am_onyx": 0.45}  # the blend that is Nous's voice
SPEED = 0.96
MAX_CHARS = 600


def _fetched(ctx: Ctx) -> Path:
    folder = Path(ctx.data) / "kokoro"
    folder.mkdir(parents=True, exist_ok=True)
    for name, sha in FILES.items():
        path = folder / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            continue
        ctx.log("fetching a model file", file=name)
        body = ctx.http.get(f"{RELEASE}/{name}", timeout=300).raise_for_status().body
        if hashlib.sha256(body).hexdigest() != sha:
            raise RuntimeError(f"{name} did not match its SHA-256")
        tmp = path.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(path)
    return folder


def _kokoro(ctx: Ctx) -> Any:
    from kokoro_onnx import Kokoro

    folder = _fetched(ctx)
    return Kokoro(str(folder / "kokoro-v1.0.int8.onnx"), str(folder / "voices-v1.0.bin"))


def _style(k: Any, voice: str | None) -> tuple[Any, str]:
    if voice and voice != "nous":
        return voice, voice
    mixed = sum(k.get_voice_style(name) * weight for name, weight in NOUS.items())
    return mixed, "nous"


def _wav(samples: Any, rate: int) -> bytes:
    import numpy as np

    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def speak(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    text = re.sub(r"\s+", " ", inputs["text"]).strip()[:MAX_CHARS]
    if not text:
        return Result.failed("speak", "There is nothing to say.")
    started = time.monotonic()
    k = _kokoro(ctx)
    style, name = _style(k, inputs.get("voice"))
    samples, rate = k.create(text, voice=style, speed=SPEED, lang="en-us")
    audio = _wav(samples, rate)
    ms = int((time.monotonic() - started) * 1000)
    seconds = round(len(samples) / rate, 2)
    ctx.emit("voice", seconds=seconds, ms=ms, chars=len(text))
    return Result.done(
        {
            "audio": base64.b64encode(audio).decode(),
            "mime": "audio/wav",
            "seconds": seconds,
            "ms": ms,
            "voice": name,
            "engine": "kokoro-onnx 0.4.9, kokoro-v1.0 int8",
            "text": text,
        }
    )


def voices(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done({"voices": ["nous", *sorted(_kokoro(ctx).get_voices())], "default": "nous", "blend": NOUS})
