"""FFmpeg-based 1080x1920 Instagram Reel renderer with safe-zone framing and motion."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from src.validate import get_ffmpeg_exe


def _build_filter_complex(
    motion: str,
    width: int,
    height: int,
    fps: int,
    duration: float,
) -> str:
    """Build FFmpeg filter_complex for safe-zone framing + motion animation."""
    if width > height:
        # Landscape (e.g. 1920x1080): fit entire screenshot without cropping, no blur
        fade_out_st = max(duration - 0.25, 0.0)
        if motion == "zoom_in":
            # Camera push-in: starts at 0.82x on dark studio bg, smoothly zooms to 1.0x
            ease = "1-pow(1-min(max(t-0.6,0)/2.2,1),3)"
            scale_expr = f"0.82+0.18*({ease})"
            fg_chain = (
                f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0b1120,setsar=1,"
                f"scale=w='iw*({scale_expr})':h='ih*({scale_expr})':eval=frame,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0b1120,"
                f"fade=t=in:st=0:d=0.25,fade=t=out:st={fade_out_st:.3f}:d=0.25"
            )
            return f"{fg_chain}[v]"

        fg_chain = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0b1120,setsar=1,"
            f"fade=t=in:st=0:d=0.25,fade=t=out:st={fade_out_st:.3f}:d=0.25"
        )
        return f"{fg_chain}[v]"

    # Portrait (e.g. 1080x1920): keep top ~15% and bottom ~22% Reel UI zones clear
    safe_w = int(width * 0.90)
    safe_h = int(height * 0.60)
    center_y_expr = f"({int(height * 0.15)}+{safe_h}/2-h/2)"

    bg_chain = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},boxblur=25:5,eq=brightness=-0.18:saturation=0.8[bg]"
    )

    if motion == "pop":
        # Ease-out cubic scale from 0.90 to 1.0 over 0.35s, then subtle continuous zoom to 1.03
        ease = "1-pow(1-min(t/0.35,1),3)"
        scale_expr = f"if(lt(t,0.35),0.90+0.10*({ease}),1.0+0.03*(t-0.35)/max({duration:.3f}-0.35,0.1))"
        fg_chain = (
            f"[0:v]scale={safe_w}:{safe_h}:force_original_aspect_ratio=decrease,"
            f"format=rgba,"
            f"scale=w='iw*({scale_expr})':h='ih*({scale_expr})':eval=frame[fg];"
            f"[bg][fg]overlay=x='(W-w)/2':y='{center_y_expr}':shortest=1[v]"
        )
    elif motion == "slide_up":
        # Ease-out cubic slide up over 0.40s + subtle continuous zoom
        ease = "1-pow(1-min(t/0.40,1),3)"
        scale_expr = f"1.0+0.025*(t/max({duration:.3f},0.1))"
        fg_chain = (
            f"[0:v]scale={safe_w}:{safe_h}:force_original_aspect_ratio=decrease,"
            f"format=rgba,"
            f"scale=w='iw*({scale_expr})':h='ih*({scale_expr})':eval=frame[fg];"
            f"[bg][fg]overlay=x='(W-w)/2':"
            f"y='if(lt(t,0.40),{center_y_expr}+260*(1-({ease})),{center_y_expr})':"
            f"shortest=1[v]"
        )
    elif motion == "slide_left":
        # Ease-out cubic slide left over 0.40s + subtle continuous zoom
        ease = "1-pow(1-min(t/0.40,1),3)"
        scale_expr = f"1.0+0.025*(t/max({duration:.3f},0.1))"
        fg_chain = (
            f"[0:v]scale={safe_w}:{safe_h}:force_original_aspect_ratio=decrease,"
            f"format=rgba,"
            f"scale=w='iw*({scale_expr})':h='ih*({scale_expr})':eval=frame[fg];"
            f"[bg][fg]overlay="
            f"x='if(lt(t,0.40),(W-w)/2+300*(1-({ease})),(W-w)/2)':"
            f"y='{center_y_expr}':shortest=1[v]"
        )
    elif motion == "fade":
        # Smooth fade-in over 0.35s + subtle continuous zoom
        scale_expr = f"1.0+0.03*(t/max({duration:.3f},0.1))"
        fg_chain = (
            f"[0:v]scale={safe_w}:{safe_h}:force_original_aspect_ratio=decrease,"
            f"format=rgba,fade=t=in:st=0:d=0.35:alpha=1,"
            f"scale=w='iw*({scale_expr})':h='ih*({scale_expr})':eval=frame[fg];"
            f"[bg][fg]overlay=x='(W-w)/2':y='{center_y_expr}':shortest=1[v]"
        )
    else:
        raise ValueError(f"Unsupported motion: {motion}")

    return f"{bg_chain};{fg_chain}"


def render_scene_clip(
    scene: dict[str, Any],
    audio_path: str | Path,
    total_duration: float,
    out_path: str | Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Render a single scene screenshot + audio into a 1080x1920 MP4 clip."""
    ffmpeg = get_ffmpeg_exe()
    out = Path(out_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    filter_complex = _build_filter_complex(
        motion=scene["motion"],
        width=width,
        height=height,
        fps=fps,
        duration=total_duration,
    )

    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-framerate",
        str(fps),
        "-t",
        f"{total_duration:.3f}",
        "-i",
        str(scene["shot"]),
        "-i",
        str(audio_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-af",
        f"apad=whole_dur={total_duration:.3f}",
        "-t",
        f"{total_duration:.3f}",
        "-r",
        str(fps),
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
        str(out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"FFmpeg failed rendering scene {scene['id']}:\n{res.stderr}"
        )
    return out


def normalize_video_clip(
    video_path: str | Path,
    out_path: str | Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
) -> Path:
    """Normalize an intro/front video clip to match scene resolution, fps, and audio."""
    ffmpeg = get_ffmpeg_exe()
    out = Path(out_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-r",
        str(fps),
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
        str(out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed normalizing intro video:\n{res.stderr}")
    return out


def concat_scene_clips(clip_paths: list[Path], output_path: str | Path) -> Path:
    """Concatenate rendered scene MP4 clips into the final output.mp4."""
    if not clip_paths:
        raise ValueError("No scene clips provided for concatenation.")

    ffmpeg = get_ffmpeg_exe()
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    concat_list = out.parent / "build" / "concat_list.txt"
    concat_list.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"file '{p.resolve().as_posix()}'" for p in clip_paths]
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-c",
        "copy",
        str(out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg concat failed:\n{res.stderr}")
    return out
