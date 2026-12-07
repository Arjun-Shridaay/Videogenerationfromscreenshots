Here is a drop-in `IMPLEMENTATION_PLAN.md` upgrade designed to take your pipeline from basic FFmpeg slide/fade clips to **production-grade commercial quality**—combining **Remotion** (for crisp UI/motion animation, spring/bezier easing, callouts, and end-card CTA) with **upgraded voiceover** (supporting a cloud TTS API like ElevenLabs for expressive/emotional delivery plus a fallback/local option, since `kokoro` had wheel/Python 3.14 compatibility issues on your setup).

Save or paste this into your repository as `IMPLEMENTATION_PLAN.md` for Antigravity to execute.

```markdown
# Production-Grade Video Generator — Implementation Plan (`1920x1080` & `1080x1920`)

## Objective
Upgrade the existing script + screenshot pipeline into a **production-grade video generator** capable of producing commercial-quality product videos (such as Packowiz showcase videos) with:
1. **Realistic, expressive human-like voiceover** (questioning cadence, dynamic emphasis, clean pronunciation mapping for TTS vs. display text, and cached audio).
2. **Production-grade motion & UI compositing** (smooth cubic/bezier easing, subtle camera drift without jarring shake, zero screenshot cropping/blur, focal UI highlights/callouts, synced captions, ducked background audio bed, and a persistent end-card CTA).

## Target Architecture
- **Orchestrator & Voiceover Engine (Python 3.11+):**
  - Keep `src/validate.py`, `src/tts.py`, and `src/cli.py` modular and backwards-compatible with `projects/<name>/manifest.json`.
  - **Voiceover Provider Strategy:**
    - Primary studio/realistic path: **ElevenLabs TTS API** (or configurable provider in `manifest.json` / `src/tts.py`, e.g., `elevenlabs` vs `edge_tts` fallback), using `ELEVENLABS_API_KEY` from environment/`.env` and `eleven_v4` or `eleven_multilingual_v2`.
    - Note on Kokoro: `kokoro` previously failed to install cleanly on Python 3.14 due to dependency wheel constraints (`spacy`/`blis`), so `edge_tts` (`en-US-AvaMultilingualNeural` / `en-US-AndrewMultilingualNeural`) remains the zero-API fallback unless running in a compatible environment.
    - Maintain **pronunciation decoupling**: `spoken_text` (e.g., `"Pakoviz"`, `"pakoviz dot com"`) is sent to TTS while `display_text` / `caption_text` preserves exact brand spelling (`"Packowiz"`, `"packowiz.com"`).
    - Cache generated audio by SHA-256 of `(provider, voice_id, model_id, rate/stability, spoken_text)` in `build/cache/`.
- **Visual & Motion Renderer:**
  - **Remotion (React / TypeScript)** as the primary production renderer for smooth `interpolate()` + `Easing.bezier()` / `spring()` motion, crisp typography, callout badges/highlights, synced captions, and a dedicated end-card CTA—while keeping the `1920×1080` (landscape) or `1080×1920` (portrait) aspect ratio configurable from `manifest.json` and ensuring screenshots are **never cropped or blurred**.
  - **FFmpeg** used for audio duration probing (`ffprobe`), background music/ambience ducking & loudness normalization, and final encoding (`H.264` `yuv420p` + `AAC` `48 kHz`).

## Recommended Folder Structure
```text
reel-generator/
├── IMPLEMENTATION_PLAN.md
├── pyproject.toml
├── .env.example # ELEVENLABS_API_KEY=...
├── src/
│   ├── cli.py # End-to-end orchestrator (validate -> TTS -> render -> mux/master)
│   ├── tts.py # Multi-provider TTS (ElevenLabs API + edge-tts fallback) + cache + ffprobe
│   ├── captions.py # Timed caption/SRT/JSON cues with brand-spelling override
│   ├── validate.py # Preflight checks (missing shots, watermarks/resolution warnings, audio/video sync)
│   └── audio_mix.py # Voice + optional background music bed ducking & loudness normalization
├── remotion-app/ # Remotion project for 1920x1080 / 1080x1920 motion & end-card
│   ├── package.json
│   ├── src/
│   │   ├── Root.tsx
│   │   ├── VideoComposition.tsx
│   │   ├── SceneCard.tsx # Uncropped screenshot framing, bezier pan/zoom/slide/pop, callouts
│   │   ├── CaptionOverlay.tsx
│   │   └── EndCardCTA.tsx # Persistent brand/URL CTA through end hold
│   └── render.mjs # Invokes Remotion render from manifest + audio metadata
├── projects/
│   └── sample_reel/
│       ├── manifest.json
│       ├── shots/
│       └── build/
└── tests/
    └── test_manifest_and_timing.py

```

## Upgraded `manifest.json` Schema

```json
{
  "title": "Packowiz Product Walkthrough",
  "width": 1920,
  "height": 1080,
  "fps": 30,
  "end_hold_sec": 1.2,
  "cta": {
    "headline": "Design Pouches & Dielines",
    "url": "packowiz.com",
    "keep_caption_visible": true
  },
  "tts": {
    "provider": "elevenlabs",
    "voice_id": "JBFqnCBsd6RMkjVDRZzb",
    "model_id": "eleven_multilingual_v2",
    "fallback_voice": "en-US-AvaMultilingualNeural",
    "rate": "+12%"
  },
  "audio_bed": {
    "enabled": true,
    "path": "assets/ambient_bed.mp3",
    "duck_db": -16
  },
  "scenes": [
    {
      "id": "01",
      "shot": "shots/1.png",
      "spoken_text": "If the seal and size on a chips or snack pouch are wrong, leaks are guaranteed!",
      "caption_text": "If the seal and size on a chips or snack pouch are wrong, leaks are guaranteed!",
      "motion": "pop",
      "pad_sec": 0.15,
      "callout": {
        "label": "Seal & Size Check",
        "x_pct": 50,
        "y_pct": 18
      }
    },
    {
      "id": "02",
      "shot": "shots/2.png",
      "spoken_text": "Set the exact width, height, end seal, and fin seal on Pakoviz.",
      "caption_text": "Set the exact width, height, end seal, and fin seal on Packowiz.",
      "motion": "slide_up",
      "pad_sec": 0.15
    },
    {
      "id": "03",
      "shot": "shots/3.png",
      "spoken_text": "Upload your artwork and check the live dieline?",
      "caption_text": "Upload your artwork and check the live dieline.",
      "motion": "slide_left",
      "pad_sec": 0.15
    },
    {
      "id": "04",
      "shot": "shots/4.png",
      "spoken_text": "See the 3D pouch preview right away at pakoviz dot com!",
      "caption_text": "See the 3D pouch preview right away at packowiz.com!",
      "motion": "fade",
      "pad_sec": 0.2
    }
  ]
}

```

## Step-by-Step Implementation Milestones

### Milestone 1: Realistic Voiceover & Pronunciation Layer (`src/tts.py`, `src/captions.py`)

1. Add `ElevenLabs` TTS support (`elevenlabs` SDK or REST API) alongside `edge-tts` fallback, controlled by `tts.provider` and `ELEVENLABS_API_KEY`.
2. Separate `spoken_text` (sent to TTS) from `caption_text` (displayed on screen) so `"Pakoviz"` / `"pakoviz dot com"` speaks naturally while `"Packowiz"` / `"packowiz.com"` renders accurately in captions.
3. Measure exact audio duration per scene using `ffprobe`, save timing metadata to `build/timing.json`, and preserve SHA-256 caching.

* **Verification:** Re-running with unchanged text hits cache; changing `spoken_text` regenerates only that scene's audio and updates `build/timing.json`.

### Milestone 2: Production Motion & Framing Engine (`remotion-app/`)

1. Render full, **uncropped** screenshots inside the target resolution (`1920×1080` default) with zero blur or shake.
2. Implement smooth `Easing.bezier(0.22, 1, 0.36, 1)` easing for `pop`, `slide_up`, `slide_left`, and `fade`, plus a gentle, non-intrusive drift (`1.0 → 1.025`) during scene hold.
3. Add optional clean callout badges (`callout`) and ensure captions + `cta` (`packowiz.com`) remain clearly visible through the full `end_hold_sec` finish.

* **Verification:** Rendered video has zero cropped UI elements, smooth non-linear motion, no shake, and visible final CTA/caption through the end hold.

### Milestone 3: Audio Mixing, Encoding & Automated QA (`src/audio_mix.py`, `src/validate.py`, `src/cli.py`)

1. Mix scene voiceovers with an optional subtle background bed (`audio_bed`) ducked under speech so voice clarity stays front and center.
2. Encode final output as `H.264` (`yuv420p`, `CRF 18`) with `AAC` (`48 kHz`) to `projects/<name>/output.mp4`.
3. Extend `src/validate.py` and `tests/test_manifest_and_timing.py` to verify resolution, active video/audio streams, and total duration match (`sum(scene_durations) + end_hold_sec` within tolerance).

* **Verification:** `python -m src.cli --project projects/sample_reel` and `python -m pytest -v` pass end-to-end.

## Definition of Done

* Single CLI command (`python -m src.cli --project projects/<name>`) produces a crisp `1920×1080` (or `1080×1920`) `.mp4` with human-like voiceover, accurate brand captions (`Packowiz` / `packowiz.com`), smooth bezier motion, zero screenshot cropping/blur/shake, and persistent end CTA.
* Source screenshots are checked/flagged before final render (e.g., warning on low-res or watermarked captures) so final output looks commercial-ready.

```

If you want, we can start right away with either wiring up the **ElevenLabs / TTS + caption spelling split** in Python or scaffolding the **Remotion composition** for `1920×1080`—which one should we tackle first?

```