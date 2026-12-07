"""Dub an existing screen-capture MP4 with timed TTS voiceovers and burned-in captions."""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.tts import generate_scene_audio
from src.validate import get_ffmpeg_exe

INPUT_VIDEO = Path(r"c:\Users\Admin\Videos\Captures\2D Dielines - PACKOWIZ - Google Chrome 2026-12-07 10-34-53.mp4")
OUT_DIR = Path("projects/dieline_capture")
BUILD_DIR = OUT_DIR / "build"

SEGMENTS = [
    {
        "id": "01",
        "start": 0.0,
        "end": 3.0,
        "spoken_text": "Need custom packaging dielines in seconds?",
        "caption_text": "Need custom packaging dielines in seconds?",
        "pad_sec": 0.0,
    },
    {
        "id": "02",
        "start": 3.0,
        "end": 7.0,
        "spoken_text": "Pick your box style on Pack-oh-wiz, tweak your exact dimensions...",
        "caption_text": "Pick your box style on Packowiz, tweak your exact dimensions...",
        "pad_sec": 0.0,
    },
    {
        "id": "03",
        "start": 7.0,
        "end": 11.0,
        "spoken_text": "...and let smart suggestions switch you to the exact variation you need.",
        "caption_text": "...and let smart suggestions switch you to the exact variation you need.",
        "pad_sec": 0.0,
    },
    {
        "id": "04",
        "start": 10.2,
        "end": 13.0,
        "spoken_text": "From 2D dieline to 3D preview—just like that.",
        "caption_text": "From 2D dieline to 3D preview—just like that.",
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
