"""Dub the Crash Bottom-B Bottle Holder screen capture with timed voiceover and captions."""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.tts import generate_scene_audio
from src.validate import get_ffmpeg_exe

INPUT_VIDEO = Path(
    r"c:\Users\Admin\Videos\Captures\Crash Bottom-B Bottle Holder (PW-BL-1030) - 3D Mockup - PACKOWIZ - Google Chrome 2026-12-07 11-23-29.mp4"
)
OUT_DIR = Path("projects/bottle_holder_capture")
BUILD_DIR = OUT_DIR / "build"

SEGMENTS = [
    {
        "id": "01",
        "start": 0.0,
        "spoken_text": "Stop designing packaging dielines from scratch.",
        "caption_text": "Custom packaging dielines in seconds",
        "pad_sec": 0.0,
    },
    {
        "id": "02",
        "start": 3.0,
        "spoken_text": "On Pack-oh-wiz, pick a production-ready box template and set your exact millimeter dimensions.",
        "caption_text": "Set exact MM dimensions & flaps",
        "pad_sec": 0.0,
    },
    {
        "id": "03",
        "start": 7.0,
        "spoken_text": "Need a different structure? Switch between crash-bottom variations in one click.",
        "caption_text": "1-click box style variations",
        "pad_sec": 0.0,
    },
    {
        "id": "04",
        "start": 11.0,
        "spoken_text": "Upload your artwork, adjust your bleed, and hit Convert to 3D...",
        "caption_text": "Map artwork & bleed automatically",
        "pad_sec": 0.0,
    },
    {
        "id": "05",
        "start": 14.8,
        "spoken_text": "...to inspect your closed box before exporting print-ready. Try now at Pack-oh-wiz dot com.",
        "caption_text": "2D to 3D in seconds • Packowiz.com",
        "pad_sec": 0.0,
    },
]


def _fmt_srt(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()

    audio_inputs: list[str] = []
    delay_filters: list[str] = []
    mix_labels: list[str] = []
    srt_lines: list[str] = []

    for idx, seg in enumerate(SEGMENTS, start=1):
        tts = generate_scene_audio(
            scene=seg,
            voice="en-US-AvaMultilingualNeural",
            rate="+22%",
            build_dir=BUILD_DIR,
        )
        audio_inputs.extend(["-i", tts["audio_path"]])
        delay_ms = int(round(seg["start"] * 1000))
        label = f"a{idx}"
        delay_filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[{label}]")
        mix_labels.append(f"[{label}]")
        srt_lines.append(
            f"{idx}\n{_fmt_srt(seg['start'])} --> {_fmt_srt(seg['start'] + tts['audio_duration'])}\n{seg['caption_text']}\n"
        )

    srt_path = BUILD_DIR / "captions.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    srt_escaped = srt_path.resolve().as_posix().replace(":", "\\:")

    filter_complex = (
        ";".join(delay_filters)
        + f";{''.join(mix_labels)}amix=inputs={len(SEGMENTS)}:duration=longest:normalize=0[vo];"
        + f"[0:v]crop=iw:ih-190:0:110,"
        + f"scale=1920:1080:force_original_aspect_ratio=decrease,"
        + f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
        + f"subtitles='{srt_escaped}':force_style='FontName=Arial,FontSize=15,"
        + "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        + "BorderStyle=1,Outline=1.5,Shadow=1,MarginV=24'[v]"
    )

    out_mp4 = OUT_DIR / "output.mp4"
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(INPUT_VIDEO),
        *audio_inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[vo]",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        "-ar",
        "44100",
        "-b:a",
        "192k",
        "-shortest",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{res.stderr}")
    print(f"Rendered {out_mp4.resolve()}")


if __name__ == "__main__":
    main()
