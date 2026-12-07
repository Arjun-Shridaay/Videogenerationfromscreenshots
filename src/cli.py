"""CLI entry point for the 1080x1920 Instagram Reel generator."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.renderer_ffmpeg import concat_scene_clips, normalize_video_clip, render_scene_clip
from src.tts import generate_scene_audio, probe_audio_duration
from src.validate import check_output_mp4, get_ffmpeg_exe, validate_manifest


def _fmt_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _write_srt(entries: list[tuple[float, float, str]], srt_path: Path) -> Path:
    lines: list[str] = []
    for idx, (start, end, text) in enumerate(entries, start=1):
        lines.append(f"{idx}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{text}\n")
    srt_path.write_text("\n".join(lines), encoding="utf-8")
    return srt_path


def _create_ig_cta_card(out_png: Path, width: int, height: int) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (width, height), (11, 17, 32))
    draw = ImageDraw.Draw(img)

    try:
        title_font = ImageFont.truetype("arialbd.ttf", 64)
        sub_font = ImageFont.truetype("arial.ttf", 34)
        btn_font = ImageFont.truetype("arialbd.ttf", 30)
    except Exception:
        title_font = ImageFont.load_default()
        sub_font = ImageFont.load_default()
        btn_font = ImageFont.load_default()

    cx, cy = width // 2, height // 2
    draw.text((cx, cy - 130), "PACKOWIZ", fill=(255, 255, 255), font=title_font, anchor="mm")
    draw.text((cx, cy - 60), "packowiz.com  •  @packowiz", fill=(148, 163, 184), font=sub_font, anchor="mm")

    buttons = [
        ("LIKE", (239, 68, 68)),
        ("SHARE", (59, 130, 246)),
        ("FOLLOW", (16, 185, 129)),
    ]
    btn_w, btn_h, gap = 220, 74, 36
    total_w = len(buttons) * btn_w + (len(buttons) - 1) * gap
    start_x = cx - total_w // 2
    btn_y = cy + 30

    for i, (label, color) in enumerate(buttons):
        x0 = start_x + i * (btn_w + gap)
        draw.rounded_rectangle([x0, btn_y, x0 + btn_w, btn_y + btn_h], radius=37, fill=color)
        draw.text((x0 + btn_w // 2, btn_y + btn_h // 2), label, fill=(255, 255, 255), font=btn_font, anchor="mm")

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def _postprocess_captions_and_music(
    raw_mp4: Path,
    srt_path: Path,
    out_mp4: Path,
    total_dur: float,
    music_path: str | None = None,
) -> None:
    import subprocess

    ffmpeg = get_ffmpeg_exe()
    srt_escaped = srt_path.resolve().as_posix().replace(":", "\\:")

    if music_path:
        music_inputs = ["-stream_loop", "-1", "-t", f"{total_dur:.3f}", "-i", music_path]
        bg_filter = f"[1:a]volume=0.10,afade=t=in:st=0:d=0.5,afade=t=out:st={max(total_dur-0.8,0):.3f}:d=0.8[bg]"
    else:
        music_inputs = ["-f", "lavfi", "-t", f"{total_dur:.3f}", "-i", "sine=frequency=196:sample_rate=44100"]
        bg_filter = f"[1:a]lowpass=f=350,volume=0.04,afade=t=in:st=0:d=0.5,afade=t=out:st={max(total_dur-0.8,0):.3f}:d=0.8[bg]"

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(raw_mp4),
        *music_inputs,
        "-filter_complex",
        (
            f"[0:v]subtitles='{srt_escaped}':force_style='FontName=Arial,FontSize=18,Bold=1,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            f"BorderStyle=1,Outline=2,Shadow=1,MarginV=28',"
            f"drawbox=x=0:y=0:w='iw*min(t/{max(total_dur,0.1):.3f},1)':h=5:color=#3b82f6@0.9:t=fill[v];"
            f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,"
            f"highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=50[vo];"
            f"{bg_filter};"
            f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=0[a]"
        ),
        "-map",
        "[v]",
        "-map",
        "[a]",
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
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg postprocess failed:\n{res.stderr}")


def run_pipeline(project_dir: str | Path) -> Path:
    """Run validation, TTS generation, scene rendering, and concatenation."""
    proj = Path(project_dir).resolve()
    manifest = validate_manifest(proj / "manifest.json")

    build_dir = proj / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    clip_paths: list[Path] = []
    srt_entries: list[tuple[float, float, str]] = []
    timing_scenes: list[dict[str, object]] = []
    cursor = 0.0

    if manifest.get("intro_video"):
        intro_out = build_dir / "intro.mp4"
        normalize_video_clip(
            manifest["intro_video"],
            intro_out,
            width=manifest["width"],
            height=manifest["height"],
            fps=manifest["fps"],
        )
        intro_dur = probe_audio_duration(intro_out)
        print(f"[intro] Normalized {manifest['intro_video']} ({intro_dur:.2f}s)")
        clip_paths.append(intro_out)
        cursor += intro_dur
    for scene in manifest["scenes"]:
        tts_info = generate_scene_audio(
            scene=scene,
            voice=manifest["voice"],
            rate=manifest["rate"],
            build_dir=build_dir,
            provider=manifest.get("tts_provider", "edge-tts"),
        )
        cache_tag = "cached" if tts_info["cache_hit"] else "generated"
        print(
            f"[scene {scene['id']}] TTS {cache_tag} "
            f"({tts_info['audio_duration']:.2f}s + {scene['pad_sec']:.2f}s pad = "
            f"{tts_info['total_duration']:.2f}s), motion={scene['motion']}"
        )

        caption_text = (
            scene.get("caption_text", scene["text"])
            .replace("Pakoviz", "Packowiz")
            .replace("pakoviz.com", "packowiz.com")
        )
        srt_entries.append((cursor, cursor + tts_info["audio_duration"], caption_text))
        timing_scenes.append(
            {
                "id": scene["id"],
                "start_sec": round(cursor, 3),
                "audio_duration_sec": round(tts_info["audio_duration"], 3),
                "total_duration_sec": round(tts_info["total_duration"], 3),
                "spoken_text": scene.get("spoken_text", scene["text"]),
                "caption_text": caption_text,
            }
        )
        cursor += tts_info["total_duration"]

        clip_path = build_dir / f"scene_{scene['id']}.mp4"
        render_scene_clip(
            scene=scene,
            audio_path=tts_info["audio_path"],
            total_duration=tts_info["total_duration"],
            out_path=clip_path,
            width=manifest["width"],
            height=manifest["height"],
            fps=manifest["fps"],
        )
        clip_paths.append(clip_path)

    cta_png = _create_ig_cta_card(build_dir / "ig_cta_card.png", manifest["width"], manifest["height"])
    cta_mp4 = build_dir / "ig_cta.mp4"
    cta_wav = build_dir / "silence_2s.wav"
    import subprocess
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            "2.0",
            str(cta_wav),
        ],
        capture_output=True,
        check=True,
    )
    render_scene_clip(
        scene={"id": "cta", "shot": str(cta_png), "motion": "fade"},
        audio_path=cta_wav,
        total_duration=2.0,
        out_path=cta_mp4,
        width=manifest["width"],
        height=manifest["height"],
        fps=manifest["fps"],
    )
    clip_paths.append(cta_mp4)
    cursor += 2.0

    import json

    raw_mp4 = build_dir / "raw_concat.mp4"
    concat_scene_clips(clip_paths, raw_mp4)
    srt_path = _write_srt(srt_entries, build_dir / "captions.srt")
    (build_dir / "timing.json").write_text(
        json.dumps({"total_duration_sec": round(cursor, 3), "scenes": timing_scenes}, indent=2),
        encoding="utf-8",
    )
    output_mp4 = proj / "output.mp4"
    _postprocess_captions_and_music(raw_mp4, srt_path, output_mp4, cursor, music_path=manifest.get("music"))
    check_output_mp4(output_mp4, manifest["width"], manifest["height"])
    print(f"Rendered {output_mp4}")
    return output_mp4


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a 1080x1920 Instagram Reel from manifest.json and screenshots."
    )
    parser.add_argument(
        "--project",
        required=True,
        help="Path to project directory containing manifest.json and shots/",
    )
    args = parser.parse_args()
    run_pipeline(args.project)


if __name__ == "__main__":
    main()
