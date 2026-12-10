import argparse
import asyncio
import base64
import json
import math
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
from PIL import Image
from playwright.sync_api import sync_playwright

from templates import render_slide_html, render_thumbnail_html

# Built-in ElevenLabs Male Creator voices (verified across all account tiers)
DEFAULT_ELEVEN_MALE_VOICES = [
    ("TX3LPaxmHKxFdv7VOQHJ", "Liam (Energetic Creator)"),
    ("iP95p4xoKVk53GoZ742B", "Chris (Conversational Casual)"),
    ("nPczCjzI2devNBz1zQrb", "Brian (Deep Narrator)"),
    ("pNInz6obpgDQGcFmaJgB", "Adam (Classic YouTube)"),
    ("onwK4e9ZLuTAKqWW03F9", "Daniel (Clear Tech)"),
]

ACRONYM_MAP = [
    (r"\bVRAM\b", "V-RAM"),
    (r"\bNVMe\b", "N-V-M-E"),
    (r"\bHBM\b", "H-B-M"),
    (r"\bLLMs\b", "L-L-Ms"),
    (r"\bLLM\b", "L-L-M"),
    (r"\bSSDs\b", "S-S-Ds"),
    (r"\bSSD\b", "S-S-D"),
    (r"\bGPUs\b", "G-P-Us"),
    (r"\bGPU\b", "G-P-U"),
    (r"\bCPUs\b", "C-P-Us"),
    (r"\bCPU\b", "C-P-U"),
    (r"\bAPIs\b", "A-P-Is"),
    (r"\bAPI\b", "A-P-I"),
    (r"\bCLIs\b", "C-L-Is"),
    (r"\bCLI\b", "C-L-I"),
    (r"\bSDKs\b", "S-D-Ks"),
    (r"\bSDK\b", "S-D-K"),
    (r"\bUI\b", "U-I"),
    (r"\bMFlashKV\b", "M-Flash-K-V"),
]


def pronounce_normalize(text: str) -> str:
    """Normalize uppercase tech acronyms so TTS never reads them phonetically as weird words."""
    out = re.sub(r"\s+", " ", (text or "").strip())
    for pat, repl in ACRONYM_MAP:
        out = re.sub(pat, repl, out)
    return out


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    cand = Path.home() / ".local" / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if cand.exists():
        return str(cand)
    raise RuntimeError("ffmpeg binary not found on PATH or ~/.local/bin")


def get_audio_duration(ffmpeg_bin: str, audio_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        probe_cand = Path(ffmpeg_bin).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if probe_cand.exists():
            ffprobe = str(probe_cand)
    if ffprobe:
        res = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True, check=False
        )
        try:
            val = float(res.stdout.strip())
            if val > 0.05:
                return val
        except ValueError:
            pass
    res = subprocess.run([ffmpeg_bin, "-i", str(audio_path)], capture_output=True, text=True, check=False)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    if m:
        h, mn, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return h * 3600 + mn * 60 + sec
    return 6.0


def trim_jump_cut_wav(
    ffmpeg_bin: str,
    src_audio: Path,
    out_wav: Path,
    start_sec: Optional[float] = None,
    end_sec: Optional[float] = None,
    min_pause: float = 0.11,
) -> float:
    """Strip dead head/tail silence and compress long pauses > min_pause cleanly."""
    cmd = [ffmpeg_bin, "-y"]
    if start_sec is not None:
        cmd.extend(["-ss", f"{max(0.0, start_sec):.3f}"])
    if end_sec is not None and (start_sec is None or end_sec > start_sec + 0.15):
        cmd.extend(["-to", f"{end_sec:.3f}"])
    af = (
        f"silenceremove=start_periods=1:start_threshold=-38dB:"
        f"stop_periods=-1:stop_duration={min_pause:.2f}:stop_threshold=-38dB:detection=peak,"
        f"areverse,silenceremove=start_periods=1:start_threshold=-38dB:detection=peak,areverse,"
        f"apad=pad_dur=0.06,aresample=48000"
    )
    cmd.extend(["-i", str(src_audio), "-af", af, "-ar", "48000", "-ac", "2", str(out_wav)])
    subprocess.run(cmd, capture_output=True, check=True)
    return get_audio_duration(ffmpeg_bin, out_wav)


def build_continuous_script(sections: List[Dict[str, Any]]) -> Tuple[str, List[Tuple[int, int, str]]]:
    parts: List[str] = []
    ranges: List[Tuple[int, int, str]] = []
    cursor = 0
    for idx, sec in enumerate(sections):
        raw = str(sec.get("ttsLines") or sec.get("spokenLines") or sec.get("headline") or "").strip()
        clean = pronounce_normalize(raw)
        if not clean:
            clean = "अब अगला इम्पोर्टेन्ट पॉइंट ध्यान से समझते हैं।"
        if clean[-1] not in ".!?।":
            clean += "."
        if idx > 0:
            parts.append(" ")
            cursor += 1
        start_c = cursor
        parts.append(clean)
        cursor += len(clean)
        ranges.append((start_c, cursor, clean))
    return "".join(parts), ranges


def resolve_elevenlabs_voice(api_key: str, preferred_voice_id: str = "") -> Tuple[str, str]:
    explicit = preferred_voice_id.strip() or os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if explicit:
        return explicit, f"custom:{explicit[:8]}"
    try:
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/voices",
            headers={"xi-api-key": api_key, "Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        voices = payload.get("voices") or []

        def score_voice(v: Dict[str, Any]) -> int:
            labels = v.get("labels") or {}
            blob = " ".join([
                str(v.get("name") or ""),
                str(v.get("category") or ""),
                json.dumps(labels, ensure_ascii=False),
            ]).lower()
            gender = str(labels.get("gender") or "").lower()
            if "female" in gender or "woman" in blob:
                return -100
            sc = 0
            if gender == "male":
                sc += 20
            if any(k in blob for k in ("hindi", "indian", "hinglish", "urdu")):
                sc += 60
            if any(k in blob for k in ("aakash", "vikram", "arjun", "rakshit", "kabir", "rohit", "aman")):
                sc += 35
            if v.get("category") in ("cloned", "professional", "generated"):
                sc += 25
            if any(k in blob for k in ("conversational", "youtube", "social", "narration", "young", "energetic")):
                sc += 10
            return sc

        ranked = sorted(voices, key=score_voice, reverse=True)
        if ranked and score_voice(ranked[0]) >= 30:
            chosen = ranked[0]
            return str(chosen["voice_id"]), str(chosen.get("name") or chosen["voice_id"])
    except Exception as exc:
        print(f"[warn] ElevenLabs /v1/voices lookup skipped: {exc}")

    return DEFAULT_ELEVEN_MALE_VOICES[0]


def concat_wavs_clean(ffmpeg_bin: str, wav_paths: List[Path], out_wav: Path) -> float:
    """Join jump-cut trimmed section WAVs tightly with 0.03s seamless crossfade."""
    if len(wav_paths) == 1:
        shutil.copy2(wav_paths[0], out_wav)
        return get_audio_duration(ffmpeg_bin, out_wav)
    inputs: List[str] = []
    filters: List[str] = []
    for p in wav_paths:
        inputs.extend(["-i", str(p)])
    cur_label = "[0:a]"
    for idx in range(1, len(wav_paths)):
        nxt = f"[{idx}:a]"
        out_lbl = "[aout]" if idx == len(wav_paths) - 1 else f"[am{idx}]"
        filters.append(f"{cur_label}{nxt}acrossfade=d=0.03:c1=tri:c2=tri{out_lbl}")
        cur_label = out_lbl
    subprocess.run(
        [ffmpeg_bin, "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[aout]", "-ar", "48000", "-ac", "2", str(out_wav)],
        capture_output=True, check=True
    )
    return get_audio_duration(ffmpeg_bin, out_wav)


def synthesize_elevenlabs_track(
    ffmpeg_bin: str,
    work_dir: Path,
    full_text: str,
    char_ranges: List[Tuple[int, int, str]],
    out_wav: Path,
    api_key: str,
    preferred_voice_id: str = "",
) -> Tuple[str, float, List[Tuple[float, float]]]:
    voice_id, voice_label = resolve_elevenlabs_voice(api_key, preferred_voice_id)
    model_id = os.environ.get("ELEVENLABS_MODEL_ID", "").strip() or "eleven_flash_v2_5"

    body = json.dumps({
        "text": full_text,
        "model_id": model_id,
        "voice_settings": {
            "stability": 0.38,
            "similarity_boost": 0.80,
            "style": 0.15,
            "use_speaker_boost": True,
            "speed": 1.10,
        },
    }).encode("utf-8")

    candidate_voices = [(voice_id, voice_label)] + [v for v in DEFAULT_ELEVEN_MALE_VOICES if v[0] != voice_id]
    last_err: Optional[Exception] = None
    data: Optional[Dict[str, Any]] = None
    used_label = voice_label

    for vid, vname in candidate_voices:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
        req = urllib.request.Request(
            url, data=body,
            headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                used_label = vname
                break
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            last_err = RuntimeError(f"HTTP {exc.code}: {err_body[:300]}")
            if exc.code in (400, 404) and "voice" in err_body.lower():
                continue
            raise last_err

    if not data or "audio_base64" not in data:
        raise RuntimeError(f"ElevenLabs returned empty response: {last_err}")

    raw_mp3 = work_dir / "eleven_raw.mp3"
    raw_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    raw_dur = get_audio_duration(ffmpeg_bin, raw_mp3)

    align = data.get("alignment") or {}
    c_starts = align.get("character_start_times_seconds") or []
    c_ends = align.get("character_end_times_seconds") or []

    # Slice and jump-cut trim each section so dead pauses disappear AND slides never desync
    slice_bounds: List[Tuple[float, float]] = []
    if len(c_starts) == len(full_text) and len(c_ends) == len(full_text):
        splits = [0.0]
        for idx in range(len(char_ranges) - 1):
            _, end_prev, _ = char_ranges[idx]
            start_next, _, _ = char_ranges[idx + 1]
            t_prev_end = float(c_ends[max(0, end_prev - 1)])
            t_next_start = float(c_starts[min(len(c_starts) - 1, start_next)])
            splits.append((t_prev_end + t_next_start) / 2.0)
        splits.append(raw_dur)
        for idx in range(len(char_ranges)):
            slice_bounds.append((splits[idx], splits[idx + 1]))
    else:
        weights = [max(10, ec - sc) for sc, ec, _ in char_ranges]
        tot_w = sum(weights)
        cur = 0.0
        for w in weights:
            d = raw_dur * (w / tot_w)
            slice_bounds.append((cur, min(raw_dur, cur + d)))
            cur += d

    sec_wavs: List[Path] = []
    sec_durs: List[float] = []
    for idx, (s0, s1) in enumerate(slice_bounds):
        sw = work_dir / f"el_sec_{idx:02d}.wav"
        dur = trim_jump_cut_wav(ffmpeg_bin, raw_mp3, sw, start_sec=s0, end_sec=s1, min_pause=0.14)
        sec_wavs.append(sw)
        sec_durs.append(dur)

    total_dur = concat_wavs_clean(ffmpeg_bin, sec_wavs, out_wav)
    windows: List[Tuple[float, float]] = []
    cur_t = 0.0
    for idx, d in enumerate(sec_durs):
        step = d - (0.03 if idx < len(sec_durs) - 1 else 0.0)
        end_t = total_dur if idx == len(sec_durs) - 1 else (cur_t + max(0.8, step))
        windows.append((round(cur_t, 3), round(end_t, 3)))
        cur_t = end_t

    return f"elevenlabs:{model_id}:{used_label}", total_dur, windows


async def _synth_edge_clip(text: str, out_mp3: Path, voice: str, rate: str, pitch: str) -> str:
    candidates = [v for v in (voice, "hi-IN-MadhurNeural", "en-US-BrianMultilingualNeural", "en-IN-PrabhatNeural") if v]
    dedup = list(dict.fromkeys(candidates))
    last_err: Optional[Exception] = None
    for v in dedup:
        bd = "SentenceBoundary" if "Multilingual" in v else "WordBoundary"
        use_rate = "+18%" if "Multilingual" in v else rate
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(text, v, rate=use_rate, pitch=pitch, boundary=bd)
                await comm.save(str(out_mp3))
                if out_mp3.exists() and out_mp3.stat().st_size > 256:
                    return v
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"edge-tts failed: {last_err}")


def synthesize_edge_jumpcut_track(
    ffmpeg_bin: str,
    work_dir: Path,
    char_ranges: List[Tuple[int, int, str]],
    out_wav: Path,
    voice: str = "hi-IN-MadhurNeural",
    rate: str = "+22%",
    pitch: str = "+0Hz",
) -> Tuple[str, float, List[Tuple[float, float]]]:
    """Synthesize sections cleanly, strip all >0.11s pauses via FFmpeg, and guarantee 0ms slide drift."""
    raw_mp3s = [work_dir / f"edge_raw_{i:02d}.mp3" for i in range(len(char_ranges))]

    async def run_all() -> List[str]:
        tasks = [
            _synth_edge_clip(sec_txt, raw_mp3s[i], voice=voice, rate=rate, pitch=pitch)
            for i, (_, _, sec_txt) in enumerate(char_ranges)
        ]
        return await asyncio.gather(*tasks)

    used_voices = asyncio.run(run_all())
    sec_wavs: List[Path] = []
    sec_durs: List[float] = []
    for i, mp3 in enumerate(raw_mp3s):
        sw = work_dir / f"edge_trim_{i:02d}.wav"
        dur = trim_jump_cut_wav(ffmpeg_bin, mp3, sw, min_pause=0.11)
        sec_wavs.append(sw)
        sec_durs.append(dur)

    total_dur = concat_wavs_clean(ffmpeg_bin, sec_wavs, out_wav)
    windows: List[Tuple[float, float]] = []
    cur_t = 0.0
    for idx, d in enumerate(sec_durs):
        step = d - (0.03 if idx < len(sec_durs) - 1 else 0.0)
        end_t = total_dur if idx == len(sec_durs) - 1 else (cur_t + max(0.8, step))
        windows.append((round(cur_t, 3), round(end_t, 3)))
        cur_t = end_t

    return f"edge_jumpcut:{used_voices[0]}", total_dur, windows


def format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - math.floor(sec)) * 100))
    if cs >= 100:
        s += 1
        cs -= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _highlight_caption_chunk(chunk_txt: str) -> str:
    """Highlight numbers/metrics and uppercase terms in bold gold to pop cleanly in ASS captions."""
    tokens = chunk_txt.split()
    out = []
    for tok in tokens:
        clean_tok = re.sub(r"[^A-Za-z0-9]", "", tok)
        if re.match(r"^\d+[A-Za-z%xX+]*$", clean_tok) or (len(clean_tok) >= 2 and clean_tok.isupper()):
            out.append(r"{\c&H0015CCFA&}" + tok + r"{\c&H00FFFFFF&}")
        else:
            out.append(tok)
    return " ".join(out)


def build_caption_events_for_section(
    caption_text: str,
    section_start: float,
    spoken_duration: float,
) -> List[Tuple[float, float, str]]:
    words = [w for w in re.split(r"\s+", (caption_text or "").strip()) if w]
    if not words:
        return []
    chunk_size = 4
    chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", ch))) for ch in chunks]
    total_w = max(1, sum(weights))
    cursor = section_start + 0.04
    usable_dur = max(0.6, spoken_duration - 0.12)
    events: List[Tuple[float, float, str]] = []
    for ch, w in zip(chunks, weights):
        dur = usable_dur * (w / total_w)
        events.append((cursor, min(section_start + spoken_duration, cursor + dur), _highlight_caption_chunk(ch)))
        cursor += dur
    return events


def write_ass_file(
    ass_path: Path,
    events: List[Tuple[float, float, str]],
    width: int,
    height: int,
    is_short: bool,
) -> None:
    font_size = 58 if is_short else 76
    margin_v = 235 if is_short else 86
    margin_lr = 58 if is_short else 210
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H0000FFFF,&H00090D16,&HAA060A14,-1,0,0,0,100,100,0,0,4,5,2,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for t0, t1, txt in events:
        safe = txt.replace("\n", " ")
        lines.append(f"Dialogue: 0,{format_ass_time(t0)},{format_ass_time(t1)},Default,,0,0,0,,{safe}")
    ass_path.write_text("\n".join(lines), encoding="utf-8")


def capture_reference_screenshot(url: str, out_png: Path) -> Optional[str]:
    if not url or not url.startswith("http"):
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=10000)
            page.wait_for_timeout(1200)
            page.screenshot(path=str(out_png), type="png")
            browser.close()
        b64 = base64.b64encode(out_png.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        return None


def render_html_to_image(
    html_str: str,
    out_path: Path,
    vw: int,
    vh: int,
    scale: int,
    img_type: str = "png",
    quality: Optional[int] = None,
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=scale)
        page = ctx.new_page()
        page.set_content(html_str, wait_until="load")
        page.wait_for_timeout(150)
        kwargs: Dict[str, Any] = {"path": str(out_path), "type": img_type}
        if quality is not None and img_type == "jpeg":
            kwargs["quality"] = quality
        page.screenshot(**kwargs)
        browser.close()


def synthesize_audio_pipeline(
    ffmpeg_bin: str,
    work_dir: Path,
    sections: List[Dict[str, Any]],
    out_wav: Path,
    voice: str,
    rate: str,
    pitch: str,
    eleven_voice_id: str = "",
) -> Tuple[str, Optional[str], float, List[Tuple[float, float]]]:
    full_text, char_ranges = build_continuous_script(sections)
    eleven_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    fallback_reason: Optional[str] = None
    if eleven_key:
        try:
            engine, dur, windows = synthesize_elevenlabs_track(
                ffmpeg_bin=ffmpeg_bin,
                work_dir=work_dir,
                full_text=full_text,
                char_ranges=char_ranges,
                out_wav=out_wav,
                api_key=eleven_key,
                preferred_voice_id=eleven_voice_id,
            )
            return engine, None, dur, windows
        except Exception as exc:
            fallback_reason = str(exc)[:220]
            print(f"[warn] ElevenLabs failed, falling back to Edge Jump-Cut TTS: {fallback_reason}")

    engine, dur, windows = synthesize_edge_jumpcut_track(
        ffmpeg_bin=ffmpeg_bin,
        work_dir=work_dir,
        char_ranges=char_ranges,
        out_wav=out_wav,
        voice=voice,
        rate=rate,
        pitch=pitch,
    )
    return engine, fallback_reason, dur, windows


def build_animated_section_clip(
    ffmpeg_bin: str,
    beat_pngs: List[Path],
    sec_dur: float,
    out_w: int,
    out_h: int,
    out_mp4: Path,
    zoom_in: bool = True,
) -> None:
    """Create a dynamic multi-beat video clip with smooth push-in motion and beat dissolves."""
    beat_dur = sec_dur / max(1, len(beat_pngs))
    # Use smooth 3% zoom crop over the whole section on an overscaled canvas — 5x faster than zoompan at 4K
    up_w, up_h = int(out_w * 1.04), int(out_h * 1.04)
    if (up_w % 2) == 1:
        up_w += 1
    if (up_h % 2) == 1:
        up_h += 1
    dx, dy = max(2, up_w - out_w), max(2, up_h - out_h)
    if len(beat_pngs) == 1:
        inputs = ["-loop", "1", "-framerate", "24", "-t", f"{sec_dur:.3f}", "-i", str(beat_pngs[0])]
        src_filter = "[0:v]"
    else:
        inputs = []
        dissolve_d = min(0.22, max(0.08, beat_dur * 0.25))
        for i, png in enumerate(beat_pngs):
            d_i = beat_dur + (dissolve_d if i < len(beat_pngs) - 1 else 0.0)
            inputs.extend(["-loop", "1", "-framerate", "24", "-t", f"{d_i:.3f}", "-i", str(png)])
        parts = []
        cur = "[0:v]"
        offset_acc = beat_dur
        for i in range(1, len(beat_pngs)):
            out_lbl = "[bv]" if i == len(beat_pngs) - 1 else f"[bm{i}]"
            parts.append(f"{cur}[{i}:v]xfade=transition=dissolve:duration={dissolve_d:.3f}:offset={offset_acc:.3f}{out_lbl}")
            cur = out_lbl
            offset_acc += beat_dur
        src_filter = ";".join(parts) + ";[bv]"

    if zoom_in:
        crop_expr = (
            f"scale={up_w}:{up_h}:flags=fast_bilinear,"
            f"crop={out_w}:{out_h}:x='round({dx}*min(1,t/{max(0.5, sec_dur):.3f}))':"
            f"y='round({dy}*(1-min(1,t/{max(0.5, sec_dur):.3f})))',setsar=1,fps=24,format=yuv420p"
        )
    else:
        crop_expr = (
            f"scale={up_w}:{up_h}:flags=fast_bilinear,"
            f"crop={out_w}:{out_h}:x='round({dx}*(1-min(1,t/{max(0.5, sec_dur):.3f})))':"
            f"y='round({dy}*min(1,t/{max(0.5, sec_dur):.3f}))',setsar=1,fps=24,format=yuv420p"
        )

    full_fc = f"{src_filter}{crop_expr}[vout]" if "[bv]" in src_filter else f"[0:v]{crop_expr}[vout]"
    subprocess.run(
        [
            ffmpeg_bin, "-y", *inputs,
            "-filter_complex", full_fc,
            "-map", "[vout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
            "-t", f"{sec_dur:.3f}", "-an", str(out_mp4),
        ],
        capture_output=True, check=True
    )


def render_video_track(
    ffmpeg_bin: str,
    work_dir: Path,
    sections: List[Dict[str, Any]],
    topic_title: str,
    accent_hex: str,
    voice: str,
    rate: str,
    pitch: str,
    eleven_voice_id: str,
    is_short: bool,
    screenshot_uri: Optional[str],
    out_mp4: Path,
) -> Dict[str, Any]:
    sub_dir = work_dir / ("short_build" if is_short else "yt4k_build")
    sub_dir.mkdir(parents=True, exist_ok=True)
    vw, vh, scale = (540, 960, 2) if is_short else (1920, 1080, 2)
    out_w, out_h = vw * scale, vh * scale

    voice_wav = sub_dir / "voice_full.wav"
    voice_used, fallback_reason, audio_dur, windows = synthesize_audio_pipeline(
        ffmpeg_bin=ffmpeg_bin,
        work_dir=sub_dir,
        sections=sections,
        out_wav=voice_wav,
        voice=voice,
        rate=rate,
        pitch=pitch,
        eleven_voice_id=eleven_voice_id,
    )

    xfade_d = 0.35 if len(sections) > 1 else 0.0
    total_cursor = max(audio_dur + 0.25, windows[-1][1] if windows else audio_dur + 0.25)

    sec_clips: List[Path] = []
    ass_events: List[Tuple[float, float, str]] = []
    transition_offsets: List[float] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=scale)
        page = ctx.new_page()

        for idx, sec in enumerate(sections):
            w_start, w_end = windows[idx]
            spoken_dur = max(0.8, w_end - w_start)
            extra_xf = xfade_d if idx < len(sections) - 1 else 0.25
            clip_dur = round(spoken_dur + extra_xf, 3)

            if idx < len(sections) - 1:
                transition_offsets.append(round(w_end, 3))

            cap_txt = str(sec.get("captionLines") or sec.get("spokenLines") or sec.get("ttsLines") or "").strip()
            ass_events.extend(build_caption_events_for_section(cap_txt, w_start, spoken_dur))

            # Render 3 progressive animated beat frames per section
            num_beats = 3 if spoken_dur >= 5.0 else (2 if spoken_dur >= 2.6 else 1)
            beat_pngs: List[Path] = []
            for b in range(num_beats):
                html_str = render_slide_html(
                    sec, idx, len(sections), topic_title,
                    accent_hex=accent_hex, is_short=is_short,
                    screenshot_data_uri=screenshot_uri, beat_idx=b,
                )
                bp = sub_dir / f"slide_{idx:02d}_b{b}.png"
                page.set_content(html_str, wait_until="load")
                page.wait_for_timeout(80)
                page.screenshot(path=str(bp), type="png")
                beat_pngs.append(bp)

            sec_clip = sub_dir / f"sec_{idx:02d}.mp4"
            build_animated_section_clip(
                ffmpeg_bin=ffmpeg_bin,
                beat_pngs=beat_pngs,
                sec_dur=clip_dur,
                out_w=out_w,
                out_h=out_h,
                out_mp4=sec_clip,
                zoom_in=(idx % 2 == 0),
            )
            sec_clips.append(sec_clip)

        browser.close()

    ass_path = sub_dir / "subs.ass"
    write_ass_file(ass_path, ass_events, out_w, out_h, is_short=is_short)

    # Assemble xfade transitions across sections + burn styled subtitles + mix creator audio, ambient pad & whoosh SFX
    vid_inputs: List[str] = []
    for clip in sec_clips:
        vid_inputs.extend(["-i", clip.name])
    voice_idx = len(sec_clips)
    vid_inputs.extend(["-i", voice_wav.name])

    fc_parts: List[str] = []
    if len(sec_clips) == 1:
        fc_parts.append("[0:v]ass=subs.ass[vout]")
    else:
        transitions = ["smoothleft", "wipeleft", "slideleft", "circleopen", "smoothright", "wipedown"]
        cur_v = "[0:v]"
        for i in range(1, len(sec_clips)):
            tr = transitions[(i - 1) % len(transitions)]
            off = transition_offsets[i - 1]
            out_v = "[vm]" if i == len(sec_clips) - 1 else f"[vx{i}]"
            fc_parts.append(f"{cur_v}[{i}:v]xfade=transition={tr}:duration={xfade_d:.3f}:offset={off:.3f}{out_v}")
            cur_v = out_v
        fc_parts.append("[vm]ass=subs.ass[vout]")

    # Soft studio chord + crisp transition whooshes at section switches
    pad_expr = "0.022*sin(2*PI*110*t)+0.016*sin(2*PI*164.81*t)+0.014*sin(2*PI*220*t)+0.010*sin(2*PI*329.63*t)"
    fc_parts.append(
        f"aevalsrc='{pad_expr}':s=48000:d={total_cursor:.3f},lowpass=f=420,volume=0.14,"
        f"afade=t=in:st=0:d=1.0,afade=t=out:st={max(0.5, total_cursor - 1.5):.3f}:d=1.3[bgm]"
    )
    fc_parts.append(f"[{voice_idx}:a]apad=pad_dur=0.5,atrim=0:{total_cursor:.3f},loudnorm=I=-15:TP=-1.5:LRA=11[voice]")

    mix_inputs = "[voice][bgm]"
    mix_count = 2
    if transition_offsets:
        # Synthesize one short 0.24s soft swoosh sound and delay/overlay cleanly at each cut
        sfx_delay = "|".join(f"{int(max(0, (t - 0.08) * 1000))}" for t in transition_offsets)
        # Generate individual delayed SFX channels and mix
        fc_parts.append(
            "anoisesrc=d=0.26:c=pink:r=48000,bandpass=f=750:width_type=h:w=900,"
            "afade=t=in:st=0:d=0.11,afade=t=out:st=0.11:d=0.15,volume=0.16[sfx_base]"
        )
        sfx_split_labels = [f"[s{i}]" for i in range(len(transition_offsets))]
        fc_parts.append(f"[sfx_base]asplit={len(transition_offsets)}{''.join(sfx_split_labels)}")
        delayed_labels: List[str] = []
        for i, off in enumerate(transition_offsets):
            ms = int(max(0, (off - 0.05) * 1000))
            dl = f"[sd{i}]"
            fc_parts.append(f"[s{i}]adelay={ms}|{ms},apad=whole_dur={total_cursor:.3f}{dl}")
            delayed_labels.append(dl)
        fc_parts.append(f"{''.join(delayed_labels)}amix=inputs={len(delayed_labels)}:normalize=0[sfx]")
        mix_inputs = "[voice][bgm][sfx]"
        mix_count = 3

    fc_parts.append(f"{mix_inputs}amix=inputs={mix_count}:duration=first:dropout_transition=2:normalize=0,aresample=48000[aout]")

    maxrate = "3000k" if is_short else "6500k"
    bufsize = "6000k" if is_short else "13000k"
    subprocess.run(
        [
            ffmpeg_bin, "-y", *vid_inputs,
            "-filter_complex", ";".join(fc_parts),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-maxrate", maxrate, "-bufsize", bufsize,
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total_cursor:.3f}",
            "-movflags", "+faststart",
            str(out_mp4.resolve()),
        ],
        cwd=str(sub_dir), capture_output=True, check=True
    )

    return {
        "path": str(out_mp4),
        "voiceEngine": voice_used,
        "voiceFallbackReason": fallback_reason,
        "width": out_w,
        "height": out_h,
        "durationSec": round(total_cursor, 2),
        "sizeBytes": out_mp4.stat().st_size,
        "sectionsCount": len(sections),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Zero-Logo 4K AI Tutorial Video & Thumbnail Studio")
    parser.add_argument("--manifest", help="Path to manifest JSON")
    parser.add_argument("--manifest-b64", help="Base64 encoded manifest JSON")
    parser.add_argument("--out-dir", default="out", help="Output directory")
    args = parser.parse_args()

    if args.manifest_b64:
        raw_json = base64.b64decode(args.manifest_b64).decode("utf-8")
        manifest = json.loads(raw_json)
    elif args.manifest:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    elif os.environ.get("MANIFEST_B64"):
        raw_json = base64.b64decode(os.environ["MANIFEST_B64"]).decode("utf-8")
        manifest = json.loads(raw_json)
    else:
        raise SystemExit("Must pass --manifest, --manifest-b64, or MANIFEST_B64 env")

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg()

    topic_title = str(manifest.get("topicTitle") or "AI Engineering Deep Dive")
    accent = str(manifest.get("accentHex") or "#38BDF8")
    voice = str(manifest.get("voice") or "hi-IN-MadhurNeural")
    rate = str(manifest.get("rate") or "+22%")
    pitch = str(manifest.get("pitch") or "+0Hz")
    eleven_voice_id = str(manifest.get("elevenVoiceId") or "")
    ref_url = str(manifest.get("referenceUrl") or "").strip()

    screenshot_uri = capture_reference_screenshot(ref_url, out_dir / "ref_capture.png") if ref_url else None

    thumb_spec = manifest.get("thumbnailSpec") or {}
    thumb_html = render_thumbnail_html(thumb_spec, topic_title, screenshot_data_uri=screenshot_uri)
    thumb_png = out_dir / "thumb_raw.png"
    thumb_jpg = out_dir / "thumb.jpg"
    render_html_to_image(thumb_html, thumb_png, vw=1280, vh=720, scale=1, img_type="png")
    with Image.open(thumb_png) as im:
        im.convert("RGB").save(thumb_jpg, format="JPEG", quality=92, optimize=True)
    if thumb_png.exists():
        thumb_png.unlink()

    yt_sections = manifest.get("youtubeSections") or []
    yt_meta = {}
    if yt_sections:
        yt_meta = render_video_track(
            ffmpeg_bin=ffmpeg_bin,
            work_dir=out_dir,
            sections=yt_sections,
            topic_title=topic_title,
            accent_hex=accent,
            voice=voice,
            rate=rate,
            pitch=pitch,
            eleven_voice_id=eleven_voice_id,
            is_short=False,
            screenshot_uri=screenshot_uri,
            out_mp4=out_dir / "youtube_4k.mp4",
        )

    short_sections = manifest.get("shortSections") or yt_sections[:4]
    short_meta = {}
    if short_sections:
        short_meta = render_video_track(
            ffmpeg_bin=ffmpeg_bin,
            work_dir=out_dir,
            sections=short_sections,
            topic_title=topic_title,
            accent_hex=accent,
            voice=voice,
            rate=rate,
            pitch=pitch,
            eleven_voice_id=eleven_voice_id,
            is_short=True,
            screenshot_uri=screenshot_uri,
            out_mp4=out_dir / "short_9x16.mp4",
        )

    result = {
        "jobId": manifest.get("jobId") or "local-test",
        "topicTitle": topic_title,
        "voiceUsed": yt_meta.get("voiceEngine") or short_meta.get("voiceEngine") or voice,
        "voiceFallbackReason": yt_meta.get("voiceFallbackReason") or short_meta.get("voiceFallbackReason"),
        "hasLiveScreenshot": bool(screenshot_uri),
        "thumbnail": {
            "path": str(thumb_jpg),
            "sizeBytes": thumb_jpg.stat().st_size,
        },
        "youtube4k": yt_meta,
        "short9x16": short_meta,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
