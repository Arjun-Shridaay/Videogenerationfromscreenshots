"""Build full Bottle Holder video: 3 screenshot scenes + 7.14s 3D box-closing video."""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.renderer_ffmpeg import concat_scene_clips, render_scene_clip
from src.tts import generate_scene_audio, probe_audio_duration
from src.validate import get_ffmpeg_exe

CLOSING_VIDEO = Path(
    r"c:\Users\Admin\Videos\Captures\Crash Bottom-B Bottle Holder (PW-BL-1030) - 3D Mockup - PACKOWIZ - Google Chrome 2026-12-07 11-23-29.mp4"
)
OUT_DIR = Path("projects/bottle_holder_capture")
BUILD_DIR = OUT_DIR / "build"

SHOT_SCENES = [
    {
        "id": "01",
        "shot": str((OUT_DIR / "shots/1.png").resolve()),
        "spoken_text": "Stop designing packaging dielines from scratch.",
        "caption_text": "Custom packaging dielines in seconds",
        "motion": "zoom_in",
        "pad_sec": 0.2,
    },
    {
        "id": "02",
        "shot": str((OUT_DIR / "shots/2.png").resolve()),
        "spoken_text": "On Pack-oh-wiz, pick a production-ready box template and set your exact millimeter dimensions. Need a different structure? Switch between crash-bottom variations in one click.",
        "caption_text": "Set exact MM dimensions & 1-click box style variations",
        "motion": "slide_up",
        "pad_sec": 0.2,
    },
    {
        "id": "03",
        "shot": str((OUT_DIR / "shots/3.png").resolve()),
        "spoken_text": "Upload your artwork, adjust your bleed, and hit Convert to 3D...",
        "caption_text": "Map artwork & bleed automatically",
        "motion": "slide_left",
        "pad_sec": 0.1,
    },
]

OUTRO_SEG = {
    "id": "04",
    "spoken_text": "...to inspect your closed box before exporting print-ready. Try now at Pack-oh-wiz dot com.",
    "caption_text": "2D to 3D in seconds • Packowiz.com",
    "pad_sec": 0.0,
}


def _fmt_srt(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()

    clip_paths: list[Path] = []
    srt_lines: list[str] = []
    cursor = 0.0
    srt_idx = 1

    for scene in SHOT_SCENES:
        tts = generate_scene_audio(
            scene=scene,
            voice="en-US-AvaMultilingualNeural",
            rate="+22%",
            build_dir=BUILD_DIR,
        )
        clip_path = BUILD_DIR / f"scene_{scene['id']}.mp4"
        render_scene_clip(
            scene=scene,
            audio_path=tts["audio_path"],
            total_duration=tts["total_duration"],
            out_path=clip_path,
            width=1920,
            height=1080,
            fps=30,
        )
        clip_paths.append(clip_path)
        srt_lines.append(
            f"{srt_idx}\n{_fmt_srt(cursor)} --> {_fmt_srt(cursor + tts['audio_duration'])}\n{scene['caption_text']}\n"
        )
        srt_idx += 1
        cursor += tts["total_duration"]

    # Dub the 7.14s 3D box-closing video with OUTRO_SEG
    outro_tts = generate_scene_audio(
        scene=OUTRO_SEG,
        voice="en-US-AvaMultilingualNeural",
        rate="+22%",
        build_dir=BUILD_DIR,
    )
    closing_dur = probe_audio_duration(CLOSING_VIDEO)
    closing_mp4 = BUILD_DIR / "scene_04_closing.mp4"
    cmd_closing = [
        ffmpeg,
        "-y",
        "-i",
        str(CLOSING_VIDEO),
        "-i",
        outro_tts["audio_path"],
        "-filter_complex",
        (
            "[0:v]crop=iw:ih-190:0:110,"
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[v];"
            f"[1:a]apad=whole_dur={closing_dur:.3f}[a]"
        ),
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{closing_dur:.3f}",
        "-r",
        "30",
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
        str(closing_mp4),
    ]
    res = subprocess.run(cmd_closing, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed on closing clip:\n{res.stderr}")

    clip_paths.append(closing_mp4)
    srt_lines.append(
        f"{srt_idx}\n{_fmt_srt(cursor)} --> {_fmt_srt(cursor + closing_dur)}\n{OUTRO_SEG['caption_text']}\n"
    )

    raw_mp4 = BUILD_DIR / "raw_concat.mp4"
    concat_scene_clips(clip_paths, raw_mp4)

    srt_path = BUILD_DIR / "captions.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    srt_escaped = srt_path.resolve().as_posix().replace(":", "\\:")

    out_mp4 = OUT_DIR / "output.mp4"
    cmd_burn = [
        ffmpeg,
        "-y",
        "-i",
        str(raw_mp4),
        "-vf",
        (
            f"subtitles='{srt_escaped}':force_style='FontName=Arial,FontSize=15,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            "BorderStyle=1,Outline=1.5,Shadow=1,MarginV=24'"
        ),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-c:a",
        "copy",
        str(out_mp4),
    ]
    res = subprocess.run(cmd_burn, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed burning captions:\n{res.stderr}")
    print(f"Rendered {out_mp4.resolve()}")


if __name__ == "__main__":
    main()
