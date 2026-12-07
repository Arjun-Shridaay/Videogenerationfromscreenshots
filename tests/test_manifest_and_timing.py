"""Tests for manifest validation, TTS caching, and output MP4 verification."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.tts import _cache_key
from src.validate import check_output_mp4, validate_manifest

SAMPLE_MANIFEST = Path("projects/sample_reel/manifest.json")


def test_sample_manifest_validates() -> None:
    manifest = validate_manifest(SAMPLE_MANIFEST)
    assert manifest["width"] == 1920
    assert manifest["height"] == 1080
    assert manifest["fps"] == 30
    assert len(manifest["scenes"]) == 4
    assert [s["motion"] for s in manifest["scenes"]] == ["pop", "slide_up", "slide_left", "fade"]


def test_missing_shot_fails_cleanly(tmp_path: Path) -> None:
    bad_manifest = {
        "title": "Broken",
        "scenes": [
            {
                "id": "01",
                "shot": "shots/does_not_exist.png",
                "text": "Hello world.",
                "motion": "pop",
            }
        ],
    }
    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(json.dumps(bad_manifest), encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="missing or empty"):
        validate_manifest(manifest_file)


def test_invalid_motion_fails_cleanly(tmp_path: Path) -> None:
    shot = tmp_path / "shots" / "01.png"
    shot.parent.mkdir(parents=True)
    shot.write_bytes(b"fake-png-bytes")

    bad_manifest = {
        "scenes": [
            {
                "id": "01",
                "shot": "shots/01.png",
                "text": "Hello world.",
                "motion": "spin_wildly",
            }
        ]
    }
    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(json.dumps(bad_manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="invalid motion"):
        validate_manifest(manifest_file)


def test_tts_cache_key_stability() -> None:
    k1 = _cache_key("en-US-AriaNeural", "+0%", "Hello world")
    k2 = _cache_key("en-US-AriaNeural", "+0%", "Hello world")
    k3 = _cache_key("en-US-AriaNeural", "+10%", "Hello world")
    assert k1 == k2
    assert k1 != k3


def test_output_mp4_if_present() -> None:
    output_mp4 = Path("projects/sample_reel/output.mp4")
    if not output_mp4.is_file():
        pytest.skip("output.mp4 not yet generated")
    info = check_output_mp4(output_mp4, 1920, 1080)
    assert info["width"] == 1920
    assert info["height"] == 1080
    assert info["has_audio"] is True
