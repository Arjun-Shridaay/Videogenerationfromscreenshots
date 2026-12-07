"""Manifest and media validation helpers for the Instagram Reel generator."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

VALID_MOTIONS = {"pop", "slide_up", "slide_left", "fade", "zoom_in"}


def get_ffmpeg_exe() -> str:
    """Return the path to the ffmpeg executable (PATH or imageio-ffmpeg)."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise FileNotFoundError(
            "ffmpeg not found on PATH and imageio-ffmpeg is unavailable."
        ) from exc


def get_ffprobe_exe() -> str | None:
    """Return the path to ffprobe if available on PATH, else None."""
    return shutil.which("ffprobe")


def validate_manifest(manifest_path: str | Path) -> dict[str, Any]:
    """Load and validate a project's manifest.json, returning normalized data."""
    path = Path(manifest_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Manifest not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        raise ValueError("Manifest root must be a JSON object.")

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Manifest must contain a non-empty 'scenes' list.")

    project_dir = path.parent
    width = int(data.get("width", 1080))
    height = int(data.get("height", 1920))
    fps = int(data.get("fps", 30))
    if width <= 0 or height <= 0 or fps <= 0:
        raise ValueError("Manifest width, height, and fps must be positive integers.")

    normalized_scenes: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise ValueError(f"Scene at index {idx} must be an object.")

        scene_id = str(scene.get("id", f"{idx + 1:02d}")).strip()
        if not scene_id:
            raise ValueError(f"Scene at index {idx} has an empty 'id'.")
        if scene_id in seen_ids:
            raise ValueError(f"Duplicate scene id: {scene_id}")
        seen_ids.add(scene_id)

        shot_rel = scene.get("shot")
        if not shot_rel or not isinstance(shot_rel, str):
            raise ValueError(f"Scene '{scene_id}' is missing a valid 'shot' path.")
        shot_path = (project_dir / shot_rel).resolve()
        if not shot_path.is_file() or shot_path.stat().st_size == 0:
            raise FileNotFoundError(
                f"Scene '{scene_id}' screenshot missing or empty: {shot_path}"
            )

        spoken_text = scene.get("spoken_text") or scene.get("text")
        if not spoken_text or not isinstance(spoken_text, str) or not spoken_text.strip():
            raise ValueError(f"Scene '{scene_id}' is missing non-empty 'spoken_text' or 'text'.")
        caption_text = scene.get("caption_text") or spoken_text

        motion = str(scene.get("motion", "pop")).strip().lower()
        if motion not in VALID_MOTIONS:
            raise ValueError(
                f"Scene '{scene_id}' has invalid motion '{motion}'. "
                f"Valid options: {sorted(VALID_MOTIONS)}"
            )

        pad_sec = float(scene.get("pad_sec", 0.3))
        if pad_sec < 0:
            raise ValueError(f"Scene '{scene_id}' has negative pad_sec: {pad_sec}")

        normalized_scenes.append(
            {
                "id": scene_id,
                "shot": str(shot_path),
                "shot_rel": shot_rel,
                "text": spoken_text.strip(),
                "spoken_text": spoken_text.strip(),
                "caption_text": str(caption_text).strip(),
                "motion": motion,
                "pad_sec": pad_sec,
            }
        )

    intro_video = data.get("intro_video")
    intro_video_path: str | None = None
    if intro_video:
        iv_path = (project_dir / str(intro_video)).resolve()
        if not iv_path.is_file() or iv_path.stat().st_size == 0:
            raise FileNotFoundError(f"Intro video missing or empty: {iv_path}")
        intro_video_path = str(iv_path)

    music = data.get("music")
    music_path: str | None = None
    if music:
        m_path = (project_dir / str(music)).resolve()
        if not m_path.is_file() or m_path.stat().st_size == 0:
            raise FileNotFoundError(f"Background music missing or empty: {m_path}")
        music_path = str(m_path)

    tts_cfg = data.get("tts") if isinstance(data.get("tts"), dict) else {}
    tts_provider = str(tts_cfg.get("provider", data.get("tts_provider", "edge-tts")))
    voice = str(tts_cfg.get("voice", data.get("voice", "en-US-AriaNeural")))
    rate = str(tts_cfg.get("rate", data.get("rate", "+0%")))

    return {
        "title": str(data.get("title", "Untitled Reel")),
        "fps": fps,
        "width": width,
        "height": height,
        "voice": voice,
        "rate": rate,
        "tts_provider": tts_provider,
        "intro_video": intro_video_path,
        "music": music_path,
        "project_dir": str(project_dir),
        "scenes": normalized_scenes,
    }


def check_output_mp4(mp4_path: str | Path, expected_w: int = 1080, expected_h: int = 1920) -> dict[str, Any]:
    """Verify output.mp4 exists, is non-empty, has expected dimensions, and has video+audio."""
    path = Path(mp4_path).resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Output MP4 missing or empty: {path}")

    ffprobe = get_ffprobe_exe()
    if ffprobe:
        cmd = [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height:format=duration",
            "-of",
            "json",
            str(path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        info = json.loads(res.stdout)
        streams = info.get("streams", [])
        video_streams = [s for s in streams if s.get("codec_type") == "video"]
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        if not video_streams:
            raise ValueError(f"No video stream found in {path}")
        if not audio_streams:
            raise ValueError(f"No audio stream found in {path}")
        vw = int(video_streams[0].get("width", 0))
        vh = int(video_streams[0].get("height", 0))
        if vw != expected_w or vh != expected_h:
            raise ValueError(f"Expected {expected_w}x{expected_h}, got {vw}x{vh}")
        duration = float(info.get("format", {}).get("duration", 0.0))
        return {"width": vw, "height": vh, "duration": duration, "has_audio": True}

    # Fallback: parse ffmpeg -i stderr
    ffmpeg = get_ffmpeg_exe()
    res = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True)
    stderr = res.stderr
    if f"{expected_w}x{expected_h}" not in stderr:
        raise ValueError(f"Expected {expected_w}x{expected_h} not found in ffmpeg output for {path}")
    if "Audio:" not in stderr:
        raise ValueError(f"No audio stream found in {path}")
    return {"width": expected_w, "height": expected_h, "duration": None, "has_audio": True}
