"""TTS voiceover generation (Kokoro local + edge-tts), SHA-256 caching, and duration probing."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import edge_tts

from src.validate import get_ffmpeg_exe, get_ffprobe_exe

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_KOKORO_PIPELINE = None


def _is_kokoro_voice(voice: str) -> bool:
    return voice.startswith("kokoro:") or voice.startswith(("af_", "am_", "bf_", "bm_"))


def _parse_rate_to_speed(rate: str) -> float:
    """Convert '+10%' or '-5%' to Kokoro speed float (e.g. 1.10)."""
    cleaned = rate.strip().rstrip("%")
    try:
        pct = float(cleaned)
        return max(0.5, min(2.0, 1.0 + pct / 100.0))
    except ValueError:
        return 1.0


def _cache_key(voice: str, rate: str, text: str) -> str:
    payload = f"{voice}\n{rate}\n{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def probe_audio_duration(audio_path: str | Path) -> float:
    """Return exact audio duration in seconds via ffprobe or ffmpeg fallback."""
    path = Path(audio_path).resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Audio file missing or empty: {path}")

    ffprobe = get_ffprobe_exe()
    if ffprobe:
        cmd = [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        info = json.loads(res.stdout)
        duration = float(info["format"]["duration"])
        if duration <= 0:
            raise ValueError(f"Non-positive audio duration ({duration}s) for {path}")
        return duration

    ffmpeg = get_ffmpeg_exe()
    res = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True)
    match = _DURATION_RE.search(res.stderr)
    if not match:
        raise RuntimeError(f"Could not parse duration from ffmpeg output for {path}")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if duration <= 0:
        raise ValueError(f"Non-positive audio duration ({duration}s) for {path}")
    return duration


async def _synthesize_edge_async(text: str, voice: str, rate: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_path))


def _synthesize_kokoro(text: str, voice: str, rate: str, out_wav: Path) -> None:
    global _KOKORO_PIPELINE
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    kokoro_voice = voice.removeprefix("kokoro:")
    lang_code = "b" if kokoro_voice.startswith(("bf_", "bm_")) else "a"
    if _KOKORO_PIPELINE is None or getattr(_KOKORO_PIPELINE, "lang_code", None) != lang_code:
        _KOKORO_PIPELINE = KPipeline(lang_code=lang_code)

    speed = _parse_rate_to_speed(rate)
    chunks = [audio for _, _, audio in _KOKORO_PIPELINE(text, voice=kokoro_voice, speed=speed)]
    if not chunks:
        raise RuntimeError(f"Kokoro produced no audio for text: {text!r}")
    full_audio = np.concatenate(chunks)
    sf.write(str(out_wav), full_audio, 24000)


def _synthesize_elevenlabs(text: str, voice_id: str, out_mp3: Path) -> None:
    import os
    import urllib.request

    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY environment variable is not set.")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps(
        {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.75},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        out_mp3.write_bytes(resp.read())


def generate_scene_audio(
    scene: dict[str, Any],
    voice: str,
    rate: str,
    build_dir: str | Path,
    provider: str = "edge-tts",
) -> dict[str, Any]:
    """Generate or reuse cached TTS audio for a single scene and measure duration."""
    build_path = Path(build_dir).resolve()
    cache_dir = build_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    spoken = scene.get("spoken_text") or scene["text"]
    use_elevenlabs = provider.lower() == "elevenlabs"
    use_kokoro = (not use_elevenlabs) and _is_kokoro_voice(voice)
    ext = "wav" if use_kokoro else "mp3"
    key = _cache_key(f"{provider}:{voice}", rate, spoken)
    cached_audio = cache_dir / f"{key}.{ext}"
    scene_audio = build_path / f"scene_{scene['id']}.{ext}"

    cache_hit = cached_audio.is_file() and cached_audio.stat().st_size > 0
    if not cache_hit:
        if use_elevenlabs:
            _synthesize_elevenlabs(spoken, voice, cached_audio)
        elif use_kokoro:
            _synthesize_kokoro(spoken, voice, rate, cached_audio)
        else:
            asyncio.run(_synthesize_edge_async(spoken, voice, rate, cached_audio))

    shutil.copy2(cached_audio, scene_audio)
    audio_duration = probe_audio_duration(scene_audio)
    total_duration = audio_duration + float(scene["pad_sec"])

    return {
        "audio_path": str(scene_audio),
        "audio_duration": audio_duration,
        "total_duration": total_duration,
        "cache_hit": cache_hit,
    }
